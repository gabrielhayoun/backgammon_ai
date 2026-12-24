"""The storage codec: the engine's events and match states as versioned JSON (ADR-009).

A match's log is stored for good, so its format is a contract of its own, written here
by hand rather than derived from the engine's field names: renaming a field in the
engine must never change what an old row means.

- An event is stored as its type (the engine class's name), a schema version and a
  payload (:func:`encode_event`, :func:`decode_event`). Every type is at version 1.
  When a type changes shape, its version goes up, and an upcaster turns older payloads
  into the new shape as they are read; stored events are never rewritten.
- A :class:`~backgammon_engine.MatchState` is stored as a snapshot
  (:func:`encode_state`, :func:`decode_state`) at :data:`SNAPSHOT_SCHEMA_VERSION`.
  Snapshots are caches: one that cannot be read is rebuilt from the log, so a new
  snapshot format needs no upcaster.
- :func:`gnubg_ids` gives GNU Backgammon's Position ID and Match ID of a state, stored
  next to its snapshot for debugging and imports.

Sides, win levels, phases and Crawford statuses are stored as their enum values, dice as
``[first, second]``, and a variant by its name. Decoding reads every value through
:mod:`~backgammon_server.infrastructure.postgres.readers`, so a damaged payload raises
:class:`~backgammon_server.infrastructure.postgres.readers.CodecError` naming where.

>>> from backgammon_engine import Dice, DiceRolled, Side
>>> encoded = encode_event(DiceRolled(side=Side.BLACK, dice=Dice(6, 4)))
>>> encoded.event_type, encoded.schema_version, encoded.payload
('DiceRolled', 1, {'side': 'black', 'dice': (6, 4)})
>>> decode_event("DiceRolled", 1, {"side": "black", "dice": [6, 4]})
DiceRolled(side=<Side.BLACK: 'black'>, dice=Dice(first=6, second=4))
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Protocol

from backgammon_engine import (
    DIE_FACES,
    Board,
    CheckerMove,
    CrawfordStatus,
    Cube,
    CubeDropped,
    CubeOffered,
    CubeTaken,
    Dice,
    DiceRolled,
    DieFace,
    EngineError,
    Event,
    GameStarted,
    GameState,
    GameWon,
    InvalidMatchIdError,
    InvalidPositionIdError,
    MatchCreated,
    MatchForfeited,
    MatchSettings,
    MatchState,
    MatchWon,
    OpeningRolled,
    Phase,
    Play,
    PlayMade,
    Point,
    ResignAccepted,
    ResignOffered,
    ResignRejected,
    Score,
    SeatId,
    Side,
    TurnPassed,
    WinLevel,
    encode_match_id,
    encode_position_id,
    get_variant,
)
from backgammon_server.infrastructure.postgres.readers import (
    CodecError,
    as_bool,
    as_int,
    as_member,
    as_object,
    as_sequence,
    as_text,
    field,
)

__all__ = [
    "EVENT_SCHEMA_VERSIONS",
    "SNAPSHOT_SCHEMA_VERSION",
    "EncodedEvent",
    "GnubgIds",
    "JsonObject",
    "JsonValue",
    "decode_event",
    "decode_state",
    "encode_event",
    "encode_state",
    "gnubg_ids",
]

type JsonValue = bool | int | str | Sequence[JsonValue] | Mapping[str, JsonValue] | None
"""A value JSON can hold, as the codec writes it: tuples and dicts become arrays and
objects."""

type JsonObject = Mapping[str, JsonValue]
"""A JSON object: an event's payload, or a snapshot."""

SNAPSHOT_SCHEMA_VERSION: Final = 1
"""The version of the snapshot format that :func:`encode_state` writes."""


@dataclass(frozen=True, slots=True, kw_only=True)
class EncodedEvent:
    """An event as a row of the log stores it.

    :param event_type: The engine class's name, such as ``"DiceRolled"``.
    :param schema_version: The version of the type's format the payload follows.
    :param payload: The event's facts.
    """

    event_type: str
    schema_version: int
    payload: JsonObject


@dataclass(frozen=True, slots=True, kw_only=True)
class GnubgIds:
    """GNU Backgammon's names of a state, stored next to its snapshot.

    :param position_id: The Position ID of the game on the board, with the side on turn
        on roll; ``None`` between games, or when the format cannot hold the position.
    :param match_id: The Match ID; ``None`` when the format cannot hold the match, such
        as a match to more than 32,767 points.
    """

    position_id: str | None
    match_id: str | None


# --------------------------------------------------------------------- encoding


def encode_event(event: Event) -> EncodedEvent:
    """Return ``event`` as its type, its schema version and its JSON payload.

    :param event: The engine's event.
    """
    payload: JsonObject
    match event:
        case MatchCreated():
            payload = {
                "settings": _settings(event.settings),
                "white": event.white,
                "black": event.black,
            }
        case GameStarted():
            payload = {
                "number": event.number,
                "score": _score(event.score),
                "crawford": event.crawford.value,
            }
        case OpeningRolled():
            payload = {"dice": _dice(event.dice), "opener": _side(event.opener)}
        case DiceRolled():
            payload = {"side": event.side.value, "dice": _dice(event.dice)}
        case PlayMade():
            payload = {
                "side": event.side.value,
                "play": tuple(_move(move) for move in event.play.moves),
            }
        case ResignOffered():
            payload = {"side": event.side.value, "level": event.level.value}
        case GameWon():
            payload = {
                "winner": event.winner.value,
                "level": event.level.value,
                "points": event.points,
            }
        case MatchWon():
            payload = {"winner": event.winner.value}
        case _:
            payload = {"side": event.side.value}
    event_type = type(event).__name__
    return EncodedEvent(
        event_type=event_type,
        schema_version=EVENT_SCHEMA_VERSIONS[event_type],
        payload=payload,
    )


def encode_state(state: MatchState) -> JsonObject:
    """Return the snapshot of ``state``, at :data:`SNAPSHOT_SCHEMA_VERSION`.

    :param state: The match's state.
    """
    return {
        "settings": _settings(state.settings),
        "phase": state.phase.value,
        "score": _score(state.score),
        "game": None if state.game is None else _game(state.game),
        "game_number": state.game_number,
        "crawford": state.crawford.value,
        "resignation": None if state.resignation is None else state.resignation.value,
        "winner": _side(state.winner),
    }


def gnubg_ids(state: MatchState) -> GnubgIds:
    """Return GNU Backgammon's Position ID and Match ID of ``state``, where they exist.

    :param state: The match's state.
    """
    try:
        match_id: str | None = encode_match_id(state)
    except InvalidMatchIdError:
        match_id = None
    position_id: str | None = None
    if state.game is not None:
        try:
            position_id = encode_position_id(state.game.board, state.game.turn)
        except InvalidPositionIdError:
            position_id = None
    return GnubgIds(position_id=position_id, match_id=match_id)


def _settings(settings: MatchSettings) -> JsonObject:
    """Return a match's settings; the variant by its name."""
    return {
        "length": settings.length,
        "crawford": settings.crawford,
        "jacoby": settings.jacoby,
        "max_cube": settings.max_cube,
        "variant": settings.variant.name,
    }


def _score(score: Score) -> JsonObject:
    """Return the score."""
    return {"white": score.white, "black": score.black}


def _dice(dice: Dice) -> JsonValue:
    """Return the dice, in the order they were rolled."""
    return (dice.first, dice.second)


def _side(side: Side | None) -> str | None:
    """Return a side's value, or ``None``."""
    return None if side is None else side.value


def _move(move: CheckerMove) -> JsonObject:
    """Return a checker move, in the mover's pip numbers."""
    return {
        "from": move.from_point,
        "to": move.to_point,
        "die": move.die,
        "hit": move.hit,
    }


def _game(game: GameState) -> JsonObject:
    """Return the game on the board."""
    board = game.board
    return {
        "board": {
            "white": board.white,
            "black": board.black,
            "variant": board.variant.name,
        },
        "turn": game.turn.value,
        "cube": {"value": game.cube.value, "owner": _side(game.cube.owner)},
        "dice": None if game.dice is None else _dice(game.dice),
    }


# --------------------------------------------------------------------- decoding


def decode_event(event_type: str, schema_version: int, payload: object) -> Event:
    """Return the event a row of the log holds.

    :param event_type: The engine class's name.
    :param schema_version: The version of the type's format the payload follows.
    :param payload: The payload, as JSON gives it back.
    :raises CodecError: If the type is unknown, the version is not the one this code
        reads, or the payload is malformed or refused by the engine.
    """
    decoder = _DECODERS.get(event_type)
    if decoder is None:
        msg = f"no event type is called {event_type!r}"
        raise CodecError(msg)
    current = EVENT_SCHEMA_VERSIONS[event_type]
    if schema_version != current:
        msg = (
            f"{event_type} events of schema version {schema_version} cannot be read: "
            f"this code reads version {current}"
        )
        raise CodecError(msg)
    where = f"the {event_type} event"
    data = as_object(payload, where)
    try:
        return decoder(data, where)
    except EngineError as error:
        msg = f"{where}: {error}"
        raise CodecError(msg) from error


def decode_state(data: object) -> MatchState:
    """Return the match state a snapshot holds.

    :param data: The snapshot, as JSON gives it back; at
        :data:`SNAPSHOT_SCHEMA_VERSION`.
    :raises CodecError: If the snapshot is malformed or refused by the engine.
    """
    where = "the snapshot"
    snapshot = as_object(data, where)
    try:
        return _state(snapshot, where)
    except EngineError as error:
        msg = f"{where}: {error}"
        raise CodecError(msg) from error


def _at(data: Mapping[str, object], key: str, where: str) -> tuple[object, str]:
    """Return the value of ``key`` and the place it was read from."""
    return field(data, key, where), f"{where}.{key}"


def _object_at(
    data: Mapping[str, object], key: str, where: str
) -> Mapping[str, object]:
    """Return the object under ``key``."""
    return as_object(*_at(data, key, where))


def _side_at(data: Mapping[str, object], key: str, where: str) -> Side:
    """Return the side under ``key``."""
    return as_member(Side, *_at(data, key, where))


def _optional_side_at(data: Mapping[str, object], key: str, where: str) -> Side | None:
    """Return the side under ``key``, or ``None``."""
    value, place = _at(data, key, where)
    return None if value is None else as_member(Side, value, place)


def _settings_at(data: Mapping[str, object], key: str, where: str) -> MatchSettings:
    """Return the settings under ``key``."""
    settings, place = _object_at(data, key, where), f"{where}.{key}"
    length, length_place = _at(settings, "length", place)
    return MatchSettings(
        length=None if length is None else as_int(length, length_place),
        crawford=as_bool(*_at(settings, "crawford", place)),
        jacoby=as_bool(*_at(settings, "jacoby", place)),
        max_cube=as_int(*_at(settings, "max_cube", place)),
        variant=get_variant(as_text(*_at(settings, "variant", place))),
    )


def _score_at(data: Mapping[str, object], key: str, where: str) -> Score:
    """Return the score under ``key``."""
    score, place = _object_at(data, key, where), f"{where}.{key}"
    return Score(
        white=as_int(*_at(score, "white", place)),
        black=as_int(*_at(score, "black", place)),
    )


_FACES: Final[Mapping[int, DieFace]] = MappingProxyType(
    {face: face for face in DIE_FACES}
)
"""Every die face, by its number."""


def _die(value: object, where: str) -> DieFace:
    """Return a die's face."""
    number = as_int(value, where)
    face = _FACES.get(number)
    if face is None:
        msg = f"{where}: expected a die from 1 to 6, not {number}"
        raise CodecError(msg)
    return face


def _dice_at(data: Mapping[str, object], key: str, where: str) -> Dice:
    """Return the dice under ``key``: a list of two faces."""
    value, place = _at(data, key, where)
    dice = as_sequence(value, place)
    if len(dice) != 2:  # noqa: PLR2004 (two dice)
        msg = f"{place}: expected two dice, not {len(dice)}"
        raise CodecError(msg)
    return Dice(_die(dice[0], f"{place}[0]"), _die(dice[1], f"{place}[1]"))


def _counts_at(data: Mapping[str, object], key: str, where: str) -> tuple[int, ...]:
    """Return a side's checker counts under ``key``."""
    value, place = _at(data, key, where)
    return tuple(
        as_int(count, f"{place}[{slot}]")
        for slot, count in enumerate(as_sequence(value, place))
    )


def _play_at(data: Mapping[str, object], key: str, where: str) -> Play:
    """Return the play under ``key``: its checker moves, in order."""
    value, place = _at(data, key, where)
    moves: list[CheckerMove] = []
    for index, item in enumerate(as_sequence(value, place)):
        move_place = f"{place}[{index}]"
        move = as_object(item, move_place)
        moves.append(
            CheckerMove(
                from_point=Point(as_int(*_at(move, "from", move_place))),
                to_point=Point(as_int(*_at(move, "to", move_place))),
                die=_die(*_at(move, "die", move_place)),
                hit=as_bool(*_at(move, "hit", move_place)),
            )
        )
    return Play(tuple(moves))


def _game_at(data: Mapping[str, object], key: str, where: str) -> GameState | None:
    """Return the game under ``key``, or ``None``."""
    value, place = _at(data, key, where)
    if value is None:
        return None
    game = as_object(value, place)
    board, board_place = _object_at(game, "board", place), f"{place}.board"
    cube, cube_place = _object_at(game, "cube", place), f"{place}.cube"
    dice = field(game, "dice", place)
    return GameState(
        board=Board(
            white=_counts_at(board, "white", board_place),
            black=_counts_at(board, "black", board_place),
            variant=get_variant(as_text(*_at(board, "variant", board_place))),
        ),
        turn=_side_at(game, "turn", place),
        cube=Cube(
            value=as_int(*_at(cube, "value", cube_place)),
            owner=_optional_side_at(cube, "owner", cube_place),
        ),
        dice=None if dice is None else _dice_at(game, "dice", place),
    )


def _state(snapshot: Mapping[str, object], where: str) -> MatchState:
    """Return the state a snapshot holds."""
    resignation, resignation_place = _at(snapshot, "resignation", where)
    return MatchState(
        settings=_settings_at(snapshot, "settings", where),
        phase=as_member(Phase, *_at(snapshot, "phase", where)),
        score=_score_at(snapshot, "score", where),
        game=_game_at(snapshot, "game", where),
        game_number=as_int(*_at(snapshot, "game_number", where)),
        crawford=as_member(CrawfordStatus, *_at(snapshot, "crawford", where)),
        resignation=(
            None
            if resignation is None
            else as_member(WinLevel, resignation, resignation_place)
        ),
        winner=_optional_side_at(snapshot, "winner", where),
    )


# --------------------------------------------------------------------- event decoders

type _Decoder = Callable[[Mapping[str, object], str], Event]
"""Rebuilds one type of event from its payload and the place it was read from."""


class _SideOnlyEvent(Protocol):
    """The constructor of an event whose only fact is a side."""

    def __call__(self, *, side: Side) -> Event:
        """Build the event."""


def _side_only(kind: _SideOnlyEvent) -> _Decoder:
    """Return the decoder of an event whose only fact is a side."""

    def decode(payload: Mapping[str, object], where: str) -> Event:
        return kind(side=_side_at(payload, "side", where))

    return decode


def _match_created(payload: Mapping[str, object], where: str) -> Event:
    """Rebuild a ``MatchCreated``."""
    return MatchCreated(
        settings=_settings_at(payload, "settings", where),
        white=SeatId(as_text(*_at(payload, "white", where))),
        black=SeatId(as_text(*_at(payload, "black", where))),
    )


def _game_started(payload: Mapping[str, object], where: str) -> Event:
    """Rebuild a ``GameStarted``."""
    return GameStarted(
        number=as_int(*_at(payload, "number", where)),
        score=_score_at(payload, "score", where),
        crawford=as_member(CrawfordStatus, *_at(payload, "crawford", where)),
    )


def _opening_rolled(payload: Mapping[str, object], where: str) -> Event:
    """Rebuild an ``OpeningRolled``."""
    return OpeningRolled(
        dice=_dice_at(payload, "dice", where),
        opener=_optional_side_at(payload, "opener", where),
    )


def _dice_rolled(payload: Mapping[str, object], where: str) -> Event:
    """Rebuild a ``DiceRolled``."""
    return DiceRolled(
        side=_side_at(payload, "side", where), dice=_dice_at(payload, "dice", where)
    )


def _play_made(payload: Mapping[str, object], where: str) -> Event:
    """Rebuild a ``PlayMade``."""
    return PlayMade(
        side=_side_at(payload, "side", where), play=_play_at(payload, "play", where)
    )


def _resign_offered(payload: Mapping[str, object], where: str) -> Event:
    """Rebuild a ``ResignOffered``."""
    return ResignOffered(
        side=_side_at(payload, "side", where),
        level=as_member(WinLevel, *_at(payload, "level", where)),
    )


def _game_won(payload: Mapping[str, object], where: str) -> Event:
    """Rebuild a ``GameWon``."""
    return GameWon(
        winner=_side_at(payload, "winner", where),
        level=as_member(WinLevel, *_at(payload, "level", where)),
        points=as_int(*_at(payload, "points", where)),
    )


def _match_won(payload: Mapping[str, object], where: str) -> Event:
    """Rebuild a ``MatchWon``."""
    return MatchWon(winner=_side_at(payload, "winner", where))


_DECODERS: Final[Mapping[str, _Decoder]] = MappingProxyType(
    {
        "MatchCreated": _match_created,
        "GameStarted": _game_started,
        "OpeningRolled": _opening_rolled,
        "DiceRolled": _dice_rolled,
        "PlayMade": _play_made,
        "TurnPassed": _side_only(TurnPassed),
        "CubeOffered": _side_only(CubeOffered),
        "CubeTaken": _side_only(CubeTaken),
        "CubeDropped": _side_only(CubeDropped),
        "ResignOffered": _resign_offered,
        "ResignAccepted": _side_only(ResignAccepted),
        "ResignRejected": _side_only(ResignRejected),
        "GameWon": _game_won,
        "MatchWon": _match_won,
        "MatchForfeited": _side_only(MatchForfeited),
    }
)
"""The decoder of each event type, for its current schema version."""

EVENT_SCHEMA_VERSIONS: Final[Mapping[str, int]] = MappingProxyType(
    dict.fromkeys(_DECODERS, 1)
)
"""The schema version each event type is written at and read at: 1 for every type."""
