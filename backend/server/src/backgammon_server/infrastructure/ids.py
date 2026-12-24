"""New ids: random UUIDs for users and matches, unguessable tokens for sessions."""

import secrets
import uuid
from typing import Final

from backgammon_server.application.ids import MatchId, SessionId, UserId

__all__ = ["SESSION_ID_BYTES", "RandomIdSource"]

SESSION_ID_BYTES: Final = 32
"""The randomness of a session id, in bytes: 256 bits, 43 URL-safe characters."""


class RandomIdSource:
    """Ids drawn at random, so that no two are alike and none can be guessed.

    >>> len(RandomIdSource().new_session_id())
    43
    """

    __slots__ = ()

    def new_user_id(self) -> UserId:
        """Return a new user id: a random UUID (version 4), as a string."""
        return UserId(str(uuid.uuid4()))

    def new_match_id(self) -> MatchId:
        """Return a new match id: a random UUID (version 4), as a string."""
        return MatchId(str(uuid.uuid4()))

    def new_session_id(self) -> SessionId:
        """Return a new session id: 256 random bits from :mod:`secrets`, URL-safe."""
        return SessionId(secrets.token_urlsafe(SESSION_ID_BYTES))
