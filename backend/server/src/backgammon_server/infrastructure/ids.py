"""New ids: random UUIDs, unguessable session tokens and time-ordered command ids.

Users, matches and bot tokens get random UUIDs, sessions 256-bit tokens, and the
commands the server sends itself UUIDs version 7, like the clients' command ids.
"""

import secrets
import time
import uuid
from typing import Final

from backgammon_server.application.ids import (
    BotTokenId,
    CmdId,
    MatchId,
    SessionId,
    UserId,
)

__all__ = ["CORRELATION_ID_BYTES", "SESSION_ID_BYTES", "RandomIdSource"]

CORRELATION_ID_BYTES: Final = 8
"""The randomness of a request or connection id in the logs: 64 bits."""

SESSION_ID_BYTES: Final = 32
"""The randomness of a session id, in bytes: 256 bits, 43 URL-safe characters."""


class RandomIdSource:
    """Ids drawn at random, so that no two are alike and none can be guessed.

    >>> len(RandomIdSource().new_session_id())
    43
    >>> RandomIdSource().new_cmd_id()[14]
    '7'
    """

    __slots__ = ()

    def new_user_id(self) -> UserId:
        """Return a new user id: a random UUID (version 4), as a string."""
        return UserId(str(uuid.uuid4()))

    def new_match_id(self) -> MatchId:
        """Return a new match id: a random UUID (version 4), as a string."""
        return MatchId(str(uuid.uuid4()))

    def new_bot_token_id(self) -> BotTokenId:
        """Return a new bot token id: a random UUID (version 4); not the secret."""
        return BotTokenId(str(uuid.uuid4()))

    def new_session_id(self) -> SessionId:
        """Return a new session id: 256 random bits from :mod:`secrets`, URL-safe."""
        return SessionId(secrets.token_urlsafe(SESSION_ID_BYTES))

    def new_correlation_id(self) -> str:
        """Return an id for the logs, of a request or a socket: 16 random hex digits.

        It is not a credential and names no entity: it only ties log lines together.
        """
        return secrets.token_hex(CORRELATION_ID_BYTES)

    def new_cmd_id(self) -> CmdId:
        """Return a new command id: a UUID version 7, as a client's command ids are.

        The match sessions name the commands they send themselves with it, a bot's
        decisions and the start of a game against a bot; ordered by time, these ids
        keep a match's unique index of command ids compact (ADR-005).
        """
        return CmdId(str(_uuid7()))


_MILLISECONDS: Final = (1 << 48) - 1
"""The 48 bits of a UUIDv7's timestamp: Unix time in milliseconds."""


def _uuid7() -> uuid.UUID:
    """Return a UUID version 7 (RFC 9562): the time in milliseconds, then randomness.

    Python 3.14 has ``uuid.uuid7()``; 3.13 does not, so the fields are laid out here:
    48 bits of Unix time in milliseconds, the version (7), 12 random bits, the variant
    (``10``) and 62 random bits.
    """
    unix_ms = time.time_ns() // 1_000_000
    value = (
        (unix_ms & _MILLISECONDS) << 80
        | 0x7 << 76
        | secrets.randbits(12) << 64
        | 0b10 << 62
        | secrets.randbits(62)
    )
    return uuid.UUID(int=value)
