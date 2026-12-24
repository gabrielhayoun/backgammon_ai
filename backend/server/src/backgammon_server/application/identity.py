"""Who acts on the platform: users, their sessions, and the principal of a request.

Guests, registered players and bots are all users (:class:`UserKind`), so seats,
history and ratings work the same way for everyone. A user holds roles (:class:`Role`).
A browser proves who it is with a :class:`Session`; a bot, in M3, with a token. Either
way, the use cases see a :class:`Principal`, and they make every seat and role check
against it, so the browser, bot and MCP paths get the same checks (FR-205).
"""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Self

from backgammon_server.application.ids import SessionId, UserId

__all__ = ["Principal", "Role", "Session", "User", "UserKind"]


class UserKind(Enum):
    """What kind of user someone is.

    >>> UserKind("bot") is UserKind.BOT
    True
    """

    GUEST = "guest"
    """Plays straight away behind a cookie, unrated, without signing up."""

    REGISTERED = "registered"
    """Has an account (from M3): a rating, a history and saved themes."""

    BOT = "bot"
    """A program: a built-in bot, or (from M3) an external one with its own token."""


class Role(Enum):
    """What a user may do on the platform, beyond its own seats."""

    PLAYER = "player"
    """Plays matches: starts them and acts in its own seats."""

    BOT_OWNER = "bot_owner"
    """Owns bots; it grants their management, which arrives in M3."""

    ADMIN = "admin"
    """Administers the platform: reads any match, and later manages users and bots."""


@dataclass(frozen=True, slots=True, kw_only=True)
class User:
    """A user of the platform.

    :param id: The user's id.
    :param kind: A guest, a registered player or a bot.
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
    """A browser session: an opaque id that stands for a user until it expires.

    :param id: The session id, which the session cookie carries.
    :param user_id: The user the session stands for.
    :param created_at: When the session was opened.
    :param expires_at: When the session stops being valid; after ``created_at``.
    :raises ValueError: If the session would expire before it is created, or then.
    """

    id: SessionId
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
    >>> principal.has_role(Role.PLAYER), principal.has_role(Role.ADMIN)
    (True, False)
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
        """Whether a person acts: a guest or a registered player, not a bot."""
        return self.kind is not UserKind.BOT

    def has_role(self, role: Role) -> bool:
        """Tell whether the principal holds ``role``.

        :param role: The role to check.
        """
        return role in self.roles
