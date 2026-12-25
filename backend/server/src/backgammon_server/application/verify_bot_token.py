"""Use case: turn a presented bot token into the bot's principal.

The Bot API (BG-50) takes the token from ``Authorization: Bearer`` and calls this before
any other use case, answering 401 when it refuses; from then on the bot acts as any
other principal, under the same seat and role checks (FR-205). The answer also names
the token, by its id, so that the Bot API can keep each token's limits.

The check never compares the token itself. It hashes what was presented, looks the
digest up through its unique key, and compares the digests again in constant time, so
that a store that matched loosely could not open a token. A token is a 256-bit random
secret, so its digest is not something a caller can steer: a fast hash is enough
(ADR-010). No refusal repeats, or hints at, the token.
"""

import hmac

from backgammon_server.application.bot_tokens import (
    LAST_USED_GRANULARITY,
    AuthenticatedBot,
)
from backgammon_server.application.errors import (
    InvalidBotTokenError,
    RevokedBotTokenError,
)
from backgammon_server.application.identity import Principal, UserKind
from backgammon_server.application.ports import Clock, TokenSource, UnitOfWorkFactory

__all__ = ["VerifyBotToken"]


class VerifyBotToken:
    """Find the bot that stands behind a presented token.

    :param unit_of_work: Opens the unit of work.
    :param clock: Gives the time of a use.
    :param tokens: Hashes the presented token.
    """

    __slots__ = ("_clock", "_tokens", "_unit_of_work")

    def __init__(
        self, *, unit_of_work: UnitOfWorkFactory, clock: Clock, tokens: TokenSource
    ) -> None:
        """Keep the ports."""
        self._unit_of_work = unit_of_work
        self._clock = clock
        self._tokens = tokens

    async def execute(self, presented: str) -> AuthenticatedBot:
        """Return the principal of the bot the token stands for, and the token's id.

        A live token's use is recorded, to the minute: at most one write a minute.

        :param presented: The token the client sent as its Bearer secret.
        :raises InvalidBotTokenError: If the text is not shaped like a token, no token
            has its digest, or its bot is gone or is not a bot.
        :raises RevokedBotTokenError: If the operator revoked the token.
        """
        fingerprint = self._tokens.fingerprint(presented)
        if fingerprint is None:
            raise _unknown()
        async with self._unit_of_work() as uow:
            token = await uow.bot_tokens.by_hash(fingerprint)
            if token is None or not hmac.compare_digest(
                token.token_hash.encode(), fingerprint.encode()
            ):
                raise _unknown()
            if token.is_revoked:
                msg = "this bot token was revoked: ask the operator for a new one"
                raise RevokedBotTokenError(msg)
            bot = await uow.users.get(token.bot_id)
            if bot is None or bot.kind is not UserKind.BOT:
                raise _unknown()
            now = self._clock.now()
            if (
                token.last_used_at is None
                or now - token.last_used_at >= LAST_USED_GRANULARITY
            ):
                await uow.bot_tokens.touch(token.id, at=now)
                await uow.commit()
        return AuthenticatedBot(principal=Principal.of(bot), token_id=token.id)


def _unknown() -> InvalidBotTokenError:
    """Return the refusal for a token that stands for no bot."""
    return InvalidBotTokenError("no bot stands behind this token")
