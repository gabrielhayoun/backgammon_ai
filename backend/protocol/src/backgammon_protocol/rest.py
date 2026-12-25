"""The REST bodies of the playable slice (spec BG-19, M010, Q013).

The routes are BG-23's; the bodies are defined here, with the socket's messages, so
that one package holds the whole wire contract (ADR-006). The proposed routes:

- ``POST /api/v1/guest-sessions`` answers 201 with a
  :class:`~backgammon_protocol.snapshot.UserView`, and ``GET /api/v1/me`` with the
  same;
- ``POST /api/v1/matches`` takes a :class:`CreateMatchRequest` and answers 201 with a
  :class:`~backgammon_protocol.snapshot.MatchSnapshot`, and
  ``GET /api/v1/matches/{id}`` answers with one;
- ``GET /api/v1/health`` answers with a :class:`HealthResponse`;
- every refusal answers with an :class:`ErrorResponse`.

FastAPI validates request bodies in Python mode, where the strict models refuse a JSON
array for a tuple and text for a UUID or a datetime; the request bodies here hold
only text, integers, booleans and nested models, which it reads as they are.
"""

from typing import Annotated, Final, Literal

from pydantic import Field

from backgammon_protocol.base import WireModel
from backgammon_protocol.vocabulary import Difficulty, ErrorCode, Opponent

__all__ = [
    "MAX_MATCH_LENGTH",
    "CreateMatchRequest",
    "ErrorResponse",
    "HealthResponse",
    "MatchFormat",
    "MatchToPoints",
    "MoneySession",
]

MAX_MATCH_LENGTH: Final = 64
"""The longest match: the default maximum cube, beyond which a cube can no longer win a
match outright."""


class MatchToPoints(WireModel):
    """A match to a number of points, played with the Crawford rule."""

    type: Literal["match"]
    length: int = Field(ge=1, le=MAX_MATCH_LENGTH)
    """The points a side needs to win the match."""


class MoneySession(WireModel):
    """A money session: games scored one by one, with or without the Jacoby rule."""

    type: Literal["money"]
    jacoby: bool
    """Whether gammons and backgammons count as single games while the cube is
    centred."""


type MatchFormat = Annotated[MatchToPoints | MoneySession, Field(discriminator="type")]
"""How a new match is scored: to a number of points, or for money."""


class CreateMatchRequest(WireModel):
    """Start a match: against whom, and how it is scored."""

    opponent: Opponent
    """Who plays against the user: a bot of the catalogue by its id, or the user on the
    same device."""

    format: MatchFormat
    """How the match is scored."""

    difficulty: Difficulty | None
    """How hard the bot plays, for a bot that has levels (its catalogue entry lists
    them); ``null`` for its default, and ignored for any other opponent."""


class HealthResponse(WireModel):
    """The server is up."""

    status: Literal["ok"]
    """Always ``ok``: a server that is down does not answer."""


class ErrorResponse(WireModel):
    """Why a request was refused."""

    code: ErrorCode
    """A stable code, which a client maps to a message for the user."""

    message: str = Field(min_length=1)
    """What was wrong, in words, for logs and developers."""
