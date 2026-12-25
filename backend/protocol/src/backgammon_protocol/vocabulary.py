"""The wire's vocabulary: its closed sets, its ids and its counts.

Every name here is a PEP 695 type alias, so each one becomes a named definition of the
JSON Schema, and from there a named type in the generated TypeScript (TY107 brands the
ids). The closed sets are ``Literal`` types (PY107) that carry the engine's values, but
they belong to the protocol: the mappers translate the engine's enums through explicit
tables, and the tests fail when the two vocabularies drift apart (spec BG-19, Q011).

A command id (:data:`CommandId`) is a UUIDv7 written in its canonical form: 36
lower-case characters with hyphens, such as ``01940b2e-6a00-7123-8456-0123456789ab``.
Clients create it; the server only checks it (Q004).
"""

import re
from typing import Annotated, Final, Literal, get_args
from uuid import RFC_4122, UUID

from pydantic import AfterValidator, BeforeValidator, Field, StringConstraints
from pydantic.json_schema import WithJsonSchema

__all__ = [
    "COMMAND_ID_PATTERN",
    "COMMAND_TYPES",
    "IDENTIFIER_PATTERN",
    "MAX_IDENTIFIER_LENGTH",
    "POSITION_ID_PATTERN",
    "SLOT_COUNT",
    "CommandId",
    "CommandType",
    "CrawfordStatus",
    "DecisionKind",
    "DieFace",
    "Difficulty",
    "DoubleResponse",
    "ErrorCode",
    "Identifier",
    "MatchResult",
    "MatchStatus",
    "NodeId",
    "Opponent",
    "Phase",
    "PlayId",
    "PositionId",
    "PresenceStatus",
    "Side",
    "SlotCounts",
    "TurnId",
    "UserKind",
    "WinLevel",
]

# --------------------------------------------------------------------- closed sets

type Side = Literal["white", "black"]
"""One of the two players. Each side numbers the points from its own point of view."""

type DieFace = Literal[1, 2, 3, 4, 5, 6]
"""The face a die shows."""

type Phase = Literal[
    "turn_start",
    "awaiting_play",
    "cube_offered",
    "resign_offered",
    "game_over",
    "match_over",
]
"""The phase a match is in, which decides the commands it accepts (ADR-004)."""

type WinLevel = Literal["single", "gammon", "backgammon"]
"""How much a game is won by, or the level at which a side offers to resign."""

type CrawfordStatus = Literal["none", "crawford", "post_crawford"]
"""Where a game stands under the Crawford rule."""

type UserKind = Literal["guest", "bot"]
"""What kind of user holds a seat: a guest behind a cookie, or a bot. There are no
accounts (ADR-010), so no message ever carried another kind."""

type PresenceStatus = Literal["online", "offline"]
"""Whether a seat's player is connected to the match."""

type Opponent = Identifier
"""Who plays against the user who starts a match: ``hot_seat``, the same user on the
same device, or a bot of the catalogue by its id, such as ``bot-td-1ply``
(``GET /api/v1/bots``). ``random`` still names ``bot-random``, for clients that predate
the catalogue (spec BG-63, Q007)."""

type Difficulty = Literal["easy", "medium", "hard"]
"""How hard a bot with levels plays, such as a Claude bot, whose difficulty sets the
effort it puts into each play (spec BG-65)."""

type MatchStatus = Literal["in_progress", "finished"]
"""Whether a match is still being played, or a side has won it."""

type MatchResult = Literal["won", "lost"]
"""How a finished match ended for the user who held one of its seats."""

type DoubleResponse = Literal["take", "drop"]
"""The answer to a double: play on at twice the stake, or concede the game."""

type DecisionKind = Literal["turn", "play", "double", "resignation", "next_game"]
"""What a seat must decide: how to start its turn (roll, double or resign), which play
to make, whether to take a double, whether to accept a resignation, or to start the
next game."""

type CommandType = Literal[
    "roll",
    "submit_play",
    "offer_double",
    "respond_double",
    "offer_resign",
    "respond_resign",
    "ready",
]
"""The ``type`` of a game command: the commands a seat sends to act on its match."""

type ErrorCode = Literal[
    "INVALID_MESSAGE",
    "UNSUPPORTED_PROTOCOL_VERSION",
    "STALE_TURN",
    "WRONG_PHASE",
    "WRONG_SIDE",
    "UNKNOWN_PLAY",
    "CUBE_UNAVAILABLE",
    "NOT_AUTHENTICATED",
    "FORBIDDEN",
    "NOT_FOUND",
    "LIMIT_REACHED",
    "BOT_UNAVAILABLE",
    "INTERNAL_ERROR",
]
"""Why the server refused a command or a request; stable, so clients can map each code
to a message for the user. ``LIMIT_REACHED`` arrived with the Bot API's abuse limits
(protocol version 2); ``BOT_UNAVAILABLE`` with the bot catalogue (BG-63): only REST
routes send it, so the sockets' protocol version stays 2."""

COMMAND_TYPES: Final[tuple[CommandType, ...]] = get_args(CommandType.__value__)
"""Every command type, in the canonical order in which a decision lists its actions."""

# --------------------------------------------------------------------- command ids

COMMAND_ID_PATTERN: Final = (
    r"^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
"""The canonical text of a UUIDv7: lower-case hexadecimal digits with hyphens, the
version digit 7 and a variant digit of 8, 9, a or b (RFC 9562)."""

_CANONICAL_COMMAND_ID: Final = re.compile(COMMAND_ID_PATTERN)

_UUID_VERSION: Final = 7

_EXAMPLE_COMMAND_ID: Final = "01940b2e-6a00-7123-8456-0123456789ab"


def _check_command_id_text(value: object) -> object:
    """Refuse the text of a command id unless it is a UUIDv7 in canonical form.

    :param value: The raw input: text from JSON, or a value built in Python.
    :return: ``value``, unchanged.
    :raises ValueError: If ``value`` is text in any other form.
    """
    if isinstance(value, str) and not _CANONICAL_COMMAND_ID.fullmatch(value):
        msg = (
            "a command id is a UUIDv7 written as 36 lower-case characters with "
            f"hyphens, such as {_EXAMPLE_COMMAND_ID}, not {value!r}"
        )
        raise ValueError(msg)
    return value


def _check_command_id_version(value: UUID) -> UUID:
    """Refuse a UUID that is not a UUIDv7, with the standard library's own reading.

    :param value: The parsed UUID.
    :return: ``value``, unchanged.
    :raises ValueError: If its version is not 7 or its variant not RFC 4122's.
    """
    if value.variant != RFC_4122 or value.version != _UUID_VERSION:
        msg = (
            "a command id is a UUIDv7: version 7 with the RFC 4122 variant, "
            f"not version {value.version} with the variant {value.variant!r}"
        )
        raise ValueError(msg)
    return value


type CommandId = Annotated[
    UUID,
    BeforeValidator(_check_command_id_text),
    AfterValidator(_check_command_id_version),
    WithJsonSchema(
        {
            "type": "string",
            "format": "uuid",
            "pattern": COMMAND_ID_PATTERN,
            "description": (
                "A command's id: a UUIDv7 that the client creates before the first "
                "send, written in lower case with hyphens."
            ),
        }
    ),
]
"""A command's id: a UUIDv7 the client creates, so that a command sent twice is
applied once (ADR-005)."""

# --------------------------------------------------------------------- ids and counts

type TurnId = Annotated[int, Field(ge=0)]
"""The id of a decision: commands echo the ``turn_id`` of the decision they answer,
and a command that answers an older one is refused as stale."""

type PlayId = Annotated[int, Field(ge=0)]
"""A legal play's id: its index in the graph's plays, and the id of its leaf."""

type NodeId = Annotated[int, Field(ge=0)]
"""A node's id: its index in the graph's nodes. The root is node 0."""

IDENTIFIER_PATTERN: Final = r"^[A-Za-z0-9_-]+$"
"""The characters of an identifier: letters, digits, ``-`` and ``_``, safe in a URL."""

MAX_IDENTIFIER_LENGTH: Final = 64
"""The longest identifier: room for a UUID in any of its spellings."""

type Identifier = Annotated[
    str,
    StringConstraints(
        min_length=1, max_length=MAX_IDENTIFIER_LENGTH, pattern=IDENTIFIER_PATTERN
    ),
]
"""An opaque id chosen by the server, such as a match's, a user's or a seat's."""

POSITION_ID_PATTERN: Final = r"^[A-Za-z0-9+/]{13}[AQgw]$"
"""GNU Backgammon's Position ID: 14 base64 characters, the last of which leaves its
four padding bits at zero."""

type PositionId = Annotated[str, StringConstraints(pattern=POSITION_ID_PATTERN)]
"""GNU Backgammon's Position ID of a board with a given side on roll, such as
``4HPwATDgc/ABMA`` for the starting position: for export, bug reports and tests."""

SLOT_COUNT: Final = 26
"""How many slots a side's counts have: borne off (0), the 24 points, the bar (25)."""

type SlotCounts = Annotated[
    tuple[Annotated[int, Field(ge=0)], ...],
    Field(min_length=SLOT_COUNT, max_length=SLOT_COUNT),
]
"""One side's checkers: 26 counts indexed by that side's own pip numbers, 0 for the
checkers borne off, 1 to 24 for the points and 25 for the bar."""
