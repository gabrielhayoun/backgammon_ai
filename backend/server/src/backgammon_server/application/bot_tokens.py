"""Bot tokens: the credential an outside bot presents, and what a store keeps.

An outside bot is a user of kind bot, owned by nobody. The operator, whoever runs the
server, issues it tokens from the server's command line (ADR-010, BG-49). A token is a
Bearer secret: random, shown once, and stored only as a hash. What a store keeps is a
:class:`BotToken`: the hash, a short non-secret display prefix the operator reads in a
listing, and when the token was made, last used and revoked.

Neither a secret nor a hash appears in a ``repr``, so a log line that shows a value
never leaks either.
"""

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Final, Self

from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import BotTokenId, TokenHash, UserId

__all__ = [
    "LAST_USED_GRANULARITY",
    "AuthenticatedBot",
    "BotToken",
    "IssuedToken",
    "NewToken",
]

LAST_USED_GRANULARITY: Final = timedelta(minutes=1)
"""How old a token's last use must be before a request records a new one: a token that
is used all the time costs one write a minute, not one a request."""


@dataclass(frozen=True, slots=True, kw_only=True)
class BotToken:
    """A bot token as a store keeps it: never the secret, only its hash.

    :param id: The row's id; not a secret.
    :param bot_id: The bot user the token stands for.
    :param label: What the operator calls the token, such as ``laptop``; ``None`` if it
        gave none.
    :param prefix: The first characters of the token, which the operator reads in a
        listing and gives to ``revoke``; unique, and not enough to guess the rest.
    :param token_hash: The SHA-256 digest of the token; unique.
    :param created_at: When the operator issued the token.
    :param last_used_at: When a request last used it, to the granularity of
        :data:`LAST_USED_GRANULARITY`; ``None`` if none has.
    :param revoked_at: When the operator revoked it; ``None`` while it is live.
    """

    id: BotTokenId
    bot_id: UserId
    label: str | None
    prefix: str
    token_hash: TokenHash = field(repr=False)
    created_at: datetime
    last_used_at: datetime | None = None
    revoked_at: datetime | None = None

    @property
    def is_revoked(self) -> bool:
        """Whether the operator revoked the token."""
        return self.revoked_at is not None

    def with_revocation(self, at: datetime) -> Self:
        """Return the token revoked at ``at``; a revoked token keeps its first time.

        :param at: When it is revoked.
        """
        if self.revoked_at is not None:
            return self
        return replace(self, revoked_at=at)

    def with_changes(
        self, *, revoked_at: datetime | None, used_at: datetime | None
    ) -> Self:
        """Return the token with a revocation and a use applied, when there are any.

        A store stages the two apart from the token, so that neither undoes the other,
        and reads them back through this.

        :param revoked_at: When a unit of work revoked it, if it did.
        :param used_at: When a unit of work used it, if it did.
        """
        token = self if revoked_at is None else self.with_revocation(revoked_at)
        return token if used_at is None else token.with_use(used_at)

    def conflict_with(self, other: Self) -> str | None:
        """Say why a store cannot hold both tokens, if it cannot.

        A token's id, display prefix and hash are each unique. The message names the
        key, never its value: the prefix and the hash are not for logs.

        :param other: A token the store holds.
        :return: The reason, or ``None`` if the two can live together.
        """
        if other.id == self.id:
            return f"a bot token with id {self.id} already exists"
        if other.prefix == self.prefix:
            return "a bot token with this prefix already exists"
        if other.token_hash == self.token_hash:
            return "a bot token with this hash already exists"
        return None

    def with_use(self, at: datetime) -> Self:
        """Return the token as last used at ``at``; an earlier time changes nothing.

        :param at: When it was used.
        """
        if self.last_used_at is not None and self.last_used_at >= at:
            return self
        return replace(self, last_used_at=at)


@dataclass(frozen=True, slots=True, kw_only=True)
class NewToken:
    """A token just made by the token source: its secret, and what is stored of it.

    :param secret: The Bearer secret; shown once and kept nowhere.
    :param prefix: Its display prefix.
    :param token_hash: Its digest.
    """

    secret: str = field(repr=False)
    prefix: str
    token_hash: TokenHash = field(repr=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class IssuedToken:
    """What issuing a token returns: the stored token and the secret, the only copy.

    :param token: What the store keeps.
    :param secret: The Bearer secret, which the operator copies now: it cannot be read
        again.
    """

    token: BotToken
    secret: str = field(repr=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthenticatedBot:
    """Who presented a live bot token: the bot's principal, and which token it was.

    :class:`~backgammon_server.application.verify_bot_token.VerifyBotToken` returns
    it. The Bot API acts as the principal, and keys the token's limits by its id, which
    is neither the secret nor its hash (BG-50).

    :param principal: The bot's principal.
    :param token_id: The id of the token it presented.
    """

    principal: Principal
    token_id: BotTokenId
