"""Who acts on the platform: users, their sessions, and the principal of a request.

Guests and bots are users (:class:`UserKind`), so seats and history work the same way
for everyone. A user holds a role (:class:`Role`). A browser proves who it is with a
session, whose id its cookie carries and whose hash a store keeps (:class:`Session`); a
bot, with a Bearer token. Either way, the use cases see a :class:`Principal`, and they
make every seat and role check against it, so the browser, bot and MCP paths get the
same checks (FR-205).

A session slides: one in use is extended to its full lifetime, at most once per interval
(:class:`SessionPolicy`), and the browser's cookie is written again with it
(:class:`SessionGrant`). There are no accounts (ADR-010).
"""

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import Enum
from typing import Final, Self

from backgammon_server.application.ids import SessionId, TokenHash, UserId

__all__ = [
    "DEFAULT_SESSION_LIFETIME",
    "DEFAULT_SESSION_RENEWAL",
    "Principal",
    "RemovedGuests",
    "ResolvedSession",
    "Role",
    "Session",
    "SessionGrant",
    "SessionPolicy",
    "User",
    "UserKind",
]

DEFAULT_SESSION_LIFETIME: Final = timedelta(days=30)
"""How long a guest's session lasts from its last extension, unless the composition
root says otherwise (ADR-010)."""

DEFAULT_SESSION_RENEWAL: Final = timedelta(days=1)
"""How soon after its last extension a session in use is extended again: a guest who
keeps coming back costs one write a day."""


class UserKind(Enum):
    """What kind of user someone is.

    >>> UserKind("bot") is UserKind.BOT
    True
    """

    GUEST = "guest"
    """Plays straight away behind a cookie, unrated, without signing up."""

    BOT = "bot"
    """A program: a built-in bot, or an outside one with a token the operator issued."""


class Role(Enum):
    """What a user may do on the platform, beyond reading its own matches."""

    PLAYER = "player"
    """Plays matches: starts them and acts in its own seats."""


@dataclass(frozen=True, slots=True, kw_only=True)
class User:
    """A user of the platform.

    :param id: The user's id.
    :param kind: A guest or a bot.
    :param display_name: The name other players see.
    :param roles: What the user may do.
    :param created_at: When the user was created.
    :param owner_id: The owner of a bot; ``None`` for people and for built-in bots.
    """

    id: UserId
    kind: UserKind
    display_name: str
    roles: frozenset[Role]
    created_at: datetime
    owner_id: UserId | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Session:
    """A browser session as a store keeps it: the hash of its id, never the id.

    The cookie carries the id, an opaque 256-bit secret; a store that leaks holds no
    session a visitor could use (ADR-010). The hash is out of the ``repr``, so a log
    line that shows a session leaks neither.

    :param token_hash: The SHA-256 digest of the session id; the session's key.
    :param user_id: The user the session stands for.
    :param created_at: When the session was opened.
    :param expires_at: When the session stops being valid; after ``created_at``.
    :raises ValueError: If the session would expire before it is created, or then.
    """

    token_hash: TokenHash = field(repr=False)
    user_id: UserId
    created_at: datetime
    expires_at: datetime

    def __post_init__(self) -> None:
        """Refuse a session that would never be valid."""
        if self.expires_at <= self.created_at:
            msg = (
                "a session expires after it is created: it was created at "
                f"{self.created_at.isoformat()} and would expire at "
                f"{self.expires_at.isoformat()}"
            )
            raise ValueError(msg)

    def is_expired(self, now: datetime) -> bool:
        """Tell whether the session has expired at ``now``.

        :param now: The current time.
        :return: ``True`` from ``expires_at`` on.
        """
        return now >= self.expires_at

    def extended_to(self, expires_at: datetime) -> Self:
        """Return the session expiring at ``expires_at``, if that is later.

        A session never gets shorter: two extensions that race leave the later one.

        :param expires_at: The new expiry.
        """
        if expires_at <= self.expires_at:
            return self
        return replace(self, expires_at=expires_at)


@dataclass(frozen=True, slots=True)
class SessionPolicy:
    """How long a session lasts, and how often a session in use is extended.

    A session in use is extended to its full lifetime, but not at every request: only
    once ``renewal`` has passed since its last extension, so that a guest who keeps
    coming back costs one write per ``renewal``, and a guest who stays away for the
    lifetime loses its session.

    :param lifetime: How long a session lasts from its creation or last extension.
    :param renewal: How soon after that it is extended again; positive and under
        ``lifetime``.
    :raises ValueError: If ``renewal`` is not positive and under ``lifetime``.

    >>> from datetime import UTC
    >>> policy = SessionPolicy(lifetime=timedelta(days=30), renewal=timedelta(days=1))
    >>> start = datetime(2026, 12, 25, tzinfo=UTC)
    >>> session = Session(
    ...     token_hash=TokenHash("a1"),
    ...     user_id=UserId("u-1"),
    ...     created_at=start,
    ...     expires_at=policy.expiry_from(start),
    ... )
    >>> policy.is_due(session, start + timedelta(hours=23))
    False
    >>> policy.is_due(session, start + timedelta(days=1))
    True
    """

    lifetime: timedelta = DEFAULT_SESSION_LIFETIME
    renewal: timedelta = DEFAULT_SESSION_RENEWAL

    def __post_init__(self) -> None:
        """Refuse a policy that would never extend, or extend at every request."""
        if not timedelta(0) < self.renewal < self.lifetime:
            msg = (
                f"a session's renewal interval is positive and under its lifetime: "
                f"the renewal is {self.renewal} and the lifetime {self.lifetime}"
            )
            raise ValueError(msg)

    def expiry_from(self, now: datetime) -> datetime:
        """Return when a session created or extended at ``now`` expires.

        :param now: The current time.
        """
        return now + self.lifetime

    def is_due(self, session: Session, now: datetime) -> bool:
        """Tell whether a session in use at ``now`` is extended.

        It is, from ``renewal`` after its last extension on: a session extended at
        ``t`` expires at ``t + lifetime``, so it is due when no more than ``lifetime -
        renewal`` of it is left. An extension then expires later than the session did.

        :param session: A session that has not expired.
        :param now: The current time.
        """
        return session.expires_at - now <= self.lifetime - self.renewal


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionGrant:
    """What the browser's cookie carries after a session starts or slides.

    :param secret: The session's id, the cookie's value; a secret, so out of the
        ``repr``.
    :param max_age: How long the cookie lives from now: the session's lifetime, so that
        the cookie and the session end together.
    """

    secret: SessionId = field(repr=False)
    max_age: timedelta


@dataclass(frozen=True, slots=True, kw_only=True)
class RemovedGuests:
    """What the clean-up removed.

    :param guests: How many guests.
    :param sessions: How many sessions, theirs.
    """

    guests: int
    sessions: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Principal:
    """Who is acting: the user behind a request, a socket or a bot's decision.

    The use cases check seats and roles against it, whatever the transport.

    :param user_id: The acting user.
    :param kind: Its kind.
    :param roles: Its roles.
    :param display_name: Its name, for the delivery layer's answers.

    >>> from datetime import UTC, datetime
    >>> guest = User(
    ...     id=UserId("u-1"),
    ...     kind=UserKind.GUEST,
    ...     display_name="Guest 7F3A",
    ...     roles=frozenset({Role.PLAYER}),
    ...     created_at=datetime(2026, 12, 24, tzinfo=UTC),
    ... )
    >>> principal = Principal.of(guest)
    >>> principal.has_role(Role.PLAYER), principal.is_human
    (True, True)
    """

    user_id: UserId
    kind: UserKind
    roles: frozenset[Role]
    display_name: str

    @classmethod
    def of(cls, user: User) -> Self:
        """Return the principal of ``user``.

        :param user: The authenticated user.
        """
        return cls(
            user_id=user.id,
            kind=user.kind,
            roles=user.roles,
            display_name=user.display_name,
        )

    @property
    def is_human(self) -> bool:
        """Whether a person acts: a guest, not a bot."""
        return self.kind is UserKind.GUEST

    def has_role(self, role: Role) -> bool:
        """Tell whether the principal holds ``role``.

        :param role: The role to check.
        """
        return role in self.roles


@dataclass(frozen=True, slots=True, kw_only=True)
class ResolvedSession:
    """Who stands behind a session id, and the cookie to write if the session slid.

    :param principal: The session's user.
    :param grant: The cookie to set again: ``None`` unless the session was extended.
    """

    principal: Principal
    grant: SessionGrant | None = None
