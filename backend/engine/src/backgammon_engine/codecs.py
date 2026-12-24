"""GNU Backgammon's Position ID and Match ID: compact text for positions and matches.

GNU Backgammon names a position with a Position ID, 14 characters such as
``4HPwATDgc/ABMA`` (the starting position), and the state of a match with a Match ID,
12 characters such as ``QYkqASAAIAAA``. Both are bit strings written six bits to a
character in base64 (``A-Z``, ``a-z``, ``0-9``, ``+`` and ``/``), packed from the
lowest bit of the first byte.

- The Position ID is the position key of :mod:`backgammon_engine.keys`, padded to 80
  bits: the side not on roll, then the side on roll, each point from 1 to 24 and then
  the bar written as one ``1`` bit per checker and a closing ``0`` bit.
- The Match ID holds the cube, the side on roll, the Crawford flag, whether a game is
  being played, the side that must act, a pending double or resignation, the dice,
  the match length, both scores and whether a money session uses the Jacoby rule.
  White is GNU Backgammon's player 0, and Black its player 1.

The decoders are strict: they accept exactly the strings the encoders write, so every
ID they accept encodes back to itself, and they refuse the others with
:class:`~backgammon_engine.errors.InvalidPositionIdError` or
:class:`~backgammon_engine.errors.InvalidMatchIdError`, whose message says what is
wrong.
"""

import base64
import string
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, NewType

from backgammon_engine.board import Board
from backgammon_engine.cube import Cube
from backgammon_engine.dice import DIE_FACES, Dice
from backgammon_engine.errors import (
    InvalidBoardError,
    InvalidMatchIdError,
    InvalidPositionIdError,
    InvalidStateError,
    InvalidValueError,
)
from backgammon_engine.keys import position_key
from backgammon_engine.points import BAR, OFF, POINTS, SLOTS, Counts
from backgammon_engine.side import Side
from backgammon_engine.state import (
    CrawfordStatus,
    GameState,
    MatchSettings,
    MatchState,
    Phase,
    Score,
    WinLevel,
)
from backgammon_engine.variants import STANDARD, Variant

__all__ = [
    "MatchId",
    "PositionId",
    "decode_match_id",
    "decode_position_id",
    "encode_match_id",
    "encode_position_id",
]

PositionId = NewType("PositionId", str)
"""GNU Backgammon's Position ID: 14 base64 characters for a position and the side on
roll."""

MatchId = NewType("MatchId", str)
"""GNU Backgammon's Match ID: 12 base64 characters for the state of a match."""

_ALPHABET: Final = frozenset(string.ascii_letters + string.digits + "+/")
"""The 64 characters of base64 as GNU Backgammon writes it: no ``-``, ``_``, ``=``."""

_POSITION_ID_LENGTH: Final = 14
"""A Position ID's characters: 80 bits, six to a character, and four padding bits."""

_KEY_BYTES: Final = 10
"""A Position ID holds 80 bits: 50 slot separators and up to 30 checkers."""

_MOST_CHECKERS: Final = 15
"""The most checkers a side may have for its position to fit in 80 bits."""

_KEY_SLOTS: Final = (*POINTS, BAR)
"""The slots :func:`~backgammon_engine.keys.position_key` writes for each side, in
order: points 1 to 24, then the bar."""

_HALVES: Final = ("not on roll", "on roll")
"""The key's two halves: the side not on roll, then the side on roll."""


# --------------------------------------------------------------------- Position ID


def encode_position_id(board: Board, side: Side) -> PositionId:
    """Return GNU Backgammon's Position ID of ``board`` with ``side`` on roll.

    The ID is :func:`~backgammon_engine.keys.position_key`, padded with zero bytes to
    10 bytes, in base64 without its final ``==``.

    :param board: The position; its variant may have up to 15 checkers a side.
    :param side: The side on roll; the ID writes its opponent's checkers first.
    :return: The 14-character Position ID.
    :raises InvalidPositionIdError: If the variant has more than 15 checkers a side,
        which 80 bits cannot hold.

    >>> from backgammon_engine.board import starting_board
    >>> encode_position_id(starting_board(), Side.WHITE)
    '4HPwATDgc/ABMA'
    """
    _check_fits(board.variant)
    key = position_key(board, side)
    return PositionId(_base64(key + bytes(_KEY_BYTES - len(key))))


def decode_position_id(
    position_id: str, side: Side, variant: Variant = STANDARD
) -> Board:
    """Return the position that ``position_id`` describes, with ``side`` on roll.

    The ID's first half holds the checkers of the side not on roll and its second half
    those of ``side``; the checkers missing from the board are borne off. Only the
    strings :func:`encode_position_id` writes are accepted.

    :param position_id: The 14-character Position ID.
    :param side: The side on roll.
    :param variant: The variant of the position, which sets how many checkers each side
        has; standard backgammon by default.
    :return: The position.
    :raises InvalidPositionIdError: If ``position_id`` is not 14 base64 characters, if
        its padding bits are not zero, if it puts more checkers on the board than the
        variant has, if bits follow the last slot, if it describes no possible
        position, or if the variant has more than 15 checkers a side.

    White has opened 3-1 (8/5 6/5) and Black is on roll; the ID ends with Black's
    starting half:

    >>> board = decode_position_id("sGfwATDgc/ABMA", Side.BLACK)
    >>> board.counts(Side.WHITE)[5], board.counts(Side.WHITE)[6]
    (2, 4)
    >>> encode_position_id(board, Side.BLACK)
    'sGfwATDgc/ABMA'
    """
    _check_fits(variant)
    data = _read(
        position_id, _POSITION_ID_LENGTH, "Position ID", InvalidPositionIdError
    )
    if _base64(data) != position_id:
        msg = (
            f"{position_id!r} is not a Position ID: its last character, "
            f"{position_id[-1]!r}, sets padding bits after the 80 bits of the key; a "
            "Position ID ends with A, Q, g or w"
        )
        raise InvalidPositionIdError(msg)
    first, second = _halves(int.from_bytes(data, "little"), position_id, variant)
    white, black = (second, first) if side is Side.WHITE else (first, second)
    try:
        return Board(white=white, black=black, variant=variant)
    except InvalidBoardError as error:
        msg = f"{position_id!r} is not a valid position: {error}"
        raise InvalidPositionIdError(msg) from error


def _check_fits(variant: Variant) -> None:
    """Raise unless ``variant``'s positions fit in a Position ID's 80 bits."""
    if variant.checkers_per_side > _MOST_CHECKERS:
        msg = (
            f"a Position ID holds at most {_MOST_CHECKERS} checkers a side, and the "
            f"{variant.name} variant has {variant.checkers_per_side}"
        )
        raise InvalidPositionIdError(msg)


def _halves(value: int, position_id: str, variant: Variant) -> tuple[Counts, Counts]:
    """Read the key's two halves: the counts of the side not on roll, then on roll.

    Each slot is a run of ``1`` bits, one per checker, closed by a ``0`` bit; the
    checkers that are not on the board are borne off.
    """
    checkers = variant.checkers_per_side
    halves: list[Counts] = []
    bit = 0
    for half in _HALVES:
        counts = [0] * SLOTS
        on_board = 0
        for slot in _KEY_SLOTS:
            while value >> bit & 1:
                counts[slot] += 1
                bit += 1
            bit += 1  # the 0 bit that closes the slot
            on_board += counts[slot]
            if on_board > checkers:
                msg = (
                    f"{position_id!r} is not a Position ID of the {variant.name} "
                    f"variant: the side {half} has more checkers on the board than the "
                    f"{checkers} the variant has per side"
                )
                raise InvalidPositionIdError(msg)
        counts[OFF] = checkers - on_board
        halves.append(tuple(counts))
    if value >> bit:
        msg = (
            f"{position_id!r} is not a Position ID: bits are set after both sides' 25 "
            "slots, where only zero padding may follow"
        )
        raise InvalidPositionIdError(msg)
    return halves[0], halves[1]


# --------------------------------------------------------------------- Match ID


@dataclass(frozen=True, slots=True)
class _Field:
    """One field of a Match ID: its first bit, counted from 0, and its width in bits."""

    offset: int
    width: int


_CUBE: Final = _Field(0, 4)
"""The cube's value, as its logarithm in base 2: 0 to 15, for a cube of 1 to 32768."""

_OWNER: Final = _Field(4, 2)
"""The cube's owner: player 0, player 1, or :data:`_CENTRED`."""

_ON_ROLL: Final = _Field(6, 1)
"""The player whose turn it is: the one who rolls, plays, doubles or resigns."""

_CRAWFORD: Final = _Field(7, 1)
"""Set in the Crawford game."""

_GAME_STATE: Final = _Field(8, 3)
"""No game started, a game being played, a game over, resigned or dropped."""

_TURN: Final = _Field(11, 1)
"""The player who must act now: the player on roll, or the one answering an offer."""

_DOUBLE: Final = _Field(12, 1)
"""Set while a double is offered."""

_RESIGNATION: Final = _Field(13, 2)
"""The level of a pending resignation: 0 for none, 1 to 3 for :data:`_LEVELS`."""

_FIRST_DIE: Final = _Field(15, 3)
"""The first die, 1 to 6, or 0 before the roll."""

_SECOND_DIE: Final = _Field(18, 3)
"""The second die, 1 to 6, or 0 before the roll."""

_LENGTH: Final = _Field(21, 15)
"""The match's length, or 0 for a money session."""

_WHITE_SCORE: Final = _Field(36, 15)
"""Player 0's score: White's."""

_BLACK_SCORE: Final = _Field(51, 15)
"""Player 1's score: Black's."""

_NO_JACOBY: Final = _Field(66, 1)
"""Set when a money session does not use the Jacoby rule (spec BG-11 Q010)."""

_UNUSED: Final = _Field(67, 5)
"""The last five bits, which no field uses: always zero."""

_MATCH_ID_LENGTH: Final = 12
"""A Match ID's characters: 72 bits, six to a character, with no padding."""

_MATCH_ID_BYTES: Final = 9
"""A Match ID's 72 bits."""

_PLAYERS: Final = (Side.WHITE, Side.BLACK)
"""GNU Backgammon's players 0 and 1."""

_CENTRED: Final = 3
"""The owner field's value for a centred cube."""

_NO_GAME: Final = 0
_PLAYING: Final = 1
_GAME_OVER: Final = 2
"""The game states a match state can be in: no game, a game being played, a game
over. GNU Backgammon also writes 3 for a game ended by a resignation, and 4 by a
dropped double."""

_ENDED_BY: Final = MappingProxyType({3: "a resignation", 4: "a dropped double"})
"""The game states that record how a game ended, which a match state does not."""

_LEVELS: Final = (WinLevel.SINGLE, WinLevel.GAMMON, WinLevel.BACKGAMMON)
"""The resignation levels 1, 2 and 3."""

_IN_GAME: Final = frozenset(
    {Phase.TURN_START, Phase.AWAITING_PLAY, Phase.CUBE_OFFERED, Phase.RESIGN_OFFERED}
)
"""The phases of a game being played."""

_OFFERS: Final = frozenset({Phase.CUBE_OFFERED, Phase.RESIGN_OFFERED})
"""The phases where the side on turn has made an offer that its opponent answers."""

_LARGEST: Final = (1 << _LENGTH.width) - 1
"""The largest match length or score: 32767."""

_LARGEST_CUBE: Final = 1 << ((1 << _CUBE.width) - 1)
"""The largest cube: 32768, 2 to the 15th."""


def encode_match_id(state: MatchState) -> MatchId:
    """Return GNU Backgammon's Match ID of ``state``.

    White is player 0 and Black player 1. A game being played is game state 1, with
    the offers and dice of its phase; a finished game is game state 2, however it
    ended, and a match without a game is game state 0. The board is not part of a
    Match ID: :func:`encode_position_id` writes it, with the side on turn on roll.

    :param state: The match.
    :return: The 12-character Match ID.
    :raises InvalidMatchIdError: If the match's length or a score is above 32767, or
        the cube above 32768.

    GNU Backgammon's own example: a 9-point match at 2-4, White owning a 2-cube, and
    Black to play 5-2.

    >>> from backgammon_engine.board import starting_board
    >>> from backgammon_engine.dice import Dice
    >>> from backgammon_engine.state import GameState, MatchSettings, Score
    >>> cube = Cube(value=2, owner=Side.WHITE)
    >>> game = GameState(
    ...     board=starting_board(), turn=Side.BLACK, cube=cube, dice=Dice(5, 2)
    ... )
    >>> encode_match_id(
    ...     MatchState(
    ...         settings=MatchSettings(length=9, crawford=True, jacoby=False),
    ...         phase=Phase.AWAITING_PLAY,
    ...         score=Score(white=2, black=4),
    ...         game=game,
    ...     )
    ... )
    'QYkqASAAIAAA'
    """
    _check_ranges(state)
    settings, game = state.settings, state.game
    cube = Cube() if game is None else game.cube
    on_roll = Side.WHITE if game is None else game.turn
    dice = None if game is None else game.dice
    values = {
        _CUBE: cube.value.bit_length() - 1,
        _OWNER: _CENTRED if cube.owner is None else _PLAYERS.index(cube.owner),
        _ON_ROLL: _PLAYERS.index(on_roll),
        _CRAWFORD: int(state.crawford is CrawfordStatus.CRAWFORD),
        _GAME_STATE: _game_state(state),
        _TURN: _PLAYERS.index(on_roll.opponent if state.phase in _OFFERS else on_roll),
        _DOUBLE: int(state.phase is Phase.CUBE_OFFERED),
        _RESIGNATION: (
            0 if state.resignation is None else _LEVELS.index(state.resignation) + 1
        ),
        _FIRST_DIE: 0 if dice is None else dice.first,
        _SECOND_DIE: 0 if dice is None else dice.second,
        _LENGTH: settings.length or 0,
        _WHITE_SCORE: state.score.white,
        _BLACK_SCORE: state.score.black,
        _NO_JACOBY: int(settings.length is None and not settings.jacoby),
    }
    value = sum(number << field.offset for field, number in values.items())
    return MatchId(_base64(value.to_bytes(_MATCH_ID_BYTES, "little")))


def decode_match_id(
    match_id: str,
    position_id: str | None = None,
    *,
    settings: MatchSettings | None = None,
    game_number: int | None = None,
) -> MatchState:
    """Return the match state that ``match_id`` describes.

    A Match ID has no board: when it records a game, ``position_id`` gives it, decoded
    with the side on roll that the Match ID names. Nor does it hold every setting:
    ``settings`` gives the Crawford rule, the maximum cube and the variant, and must
    agree with the ID's length and Jacoby flag. Only the strings
    :func:`encode_match_id` writes are accepted.

    Where the ID says nothing, the state follows GNU Backgammon: a game without the
    Crawford flag, in a match with the Crawford rule, is post-Crawford when a side
    has one point to go; a finished game in which a side has reached the match's
    length ends the match, which that side wins.

    :param match_id: The 12-character Match ID.
    :param position_id: The Position ID of the game's board; needed when the Match ID
        records a game, and checked but not kept when it does not.
    :param settings: How the match is played. By default: the ID's length and Jacoby
        rule, the Crawford rule in a match, a maximum cube of 64, standard backgammon.
    :param game_number: The number of the game. By default 1 when the ID records a
        game, and 0 when it does not.
    :return: The match state.
    :raises InvalidMatchIdError: If ``match_id`` is not 12 base64 characters, if a
        field holds a value no match state gives it, if the fields contradict each
        other or the settings, if the Position ID is missing, or if they describe no
        valid match state with these settings.
    :raises InvalidPositionIdError: If ``position_id`` is not a valid Position ID.

    GNU Backgammon's own example: a 9-point match at 2-4, player 0 (White) owning a
    2-cube, and player 1 (Black) to play 5-2.

    >>> state = decode_match_id("QYkqASAAIAAA", "4HPwATDgc/ABMA")
    >>> state.phase, state.score
    (<Phase.AWAITING_PLAY: 'awaiting_play'>, Score(white=2, black=4))
    >>> state.game.cube, state.game.dice
    (Cube(value=2, owner=<Side.WHITE: 'white'>), Dice(first=5, second=2))
    >>> encode_match_id(state)
    'QYkqASAAIAAA'
    """
    data = _read(match_id, _MATCH_ID_LENGTH, "Match ID", InvalidMatchIdError)
    value = int.from_bytes(data, "little")
    if _field(value, _UNUSED):
        msg = (
            f"{match_id!r} is not a Match ID: its last five bits, 67 to 71, are "
            "unused and must be zero"
        )
        raise InvalidMatchIdError(msg)
    owner = _owner(match_id, value)
    game_state = _checked_game_state(match_id, value)
    dice = _dice(match_id, value)
    _check_turn(match_id, value, game_state, dice)
    match_settings = _settings(match_id, value, settings)
    score = Score(white=_field(value, _WHITE_SCORE), black=_field(value, _BLACK_SCORE))
    phase, winner = _phase(match_id, value, game_state, match_settings, score)
    on_roll = _PLAYERS[_field(value, _ON_ROLL)]
    game = None
    if game_state == _NO_GAME:
        if position_id is not None:
            decode_position_id(position_id, on_roll, match_settings.variant)
    elif position_id is None:
        msg = (
            f"{match_id!r} records a game, whose board comes from its Position ID: "
            "pass position_id"
        )
        raise InvalidMatchIdError(msg)
    else:
        board = decode_position_id(position_id, on_roll, match_settings.variant)
        cube = Cube(value=1 << _field(value, _CUBE), owner=owner)
        game = GameState(board=board, turn=on_roll, cube=cube, dice=dice)
    resignation = _field(value, _RESIGNATION)
    try:
        return MatchState(
            settings=match_settings,
            phase=phase,
            score=score,
            game=game,
            game_number=(
                (0 if game is None else 1) if game_number is None else game_number
            ),
            crawford=_crawford(value, match_settings, score),
            resignation=_LEVELS[resignation - 1] if resignation else None,
            winner=winner,
        )
    except InvalidStateError as error:
        msg = (
            f"{match_id!r} does not decode to a valid match state with these "
            f"settings: {error}"
        )
        raise InvalidMatchIdError(msg) from error


def _field(value: int, field: _Field) -> int:
    """Read one field of a Match ID's bits."""
    return value >> field.offset & ((1 << field.width) - 1)


def _checked_game_state(match_id: str, value: int) -> int:
    """Return the game state, if it is one a match state can be in."""
    game_state = _field(value, _GAME_STATE)
    if game_state in _ENDED_BY:
        msg = (
            f"{match_id!r} cannot be read: it records a game ended by "
            f"{_ENDED_BY[game_state]} (game state {game_state}); a match state does "
            "not record how a game ended, so only game states 0, 1 and 2 are read"
        )
        raise InvalidMatchIdError(msg)
    if game_state > _GAME_OVER:
        msg = (
            f"{match_id!r} is not a Match ID: game state {game_state} is not one of "
            "GNU Backgammon's: 0, no game; 1, playing; 2, game over; 3, resigned; 4, "
            "dropped"
        )
        raise InvalidMatchIdError(msg)
    return game_state


def _dice(match_id: str, value: int) -> Dice | None:
    """Return the dice, or ``None`` before the roll."""
    first, second = _field(value, _FIRST_DIE), _field(value, _SECOND_DIE)
    for die in (first, second):
        if die > len(DIE_FACES):
            msg = (
                f"{match_id!r} is not a Match ID: a die shows 1 to 6, or 0 before the "
                f"roll, not {die}"
            )
            raise InvalidMatchIdError(msg)
    if not first and not second:
        return None
    if not first or not second:
        msg = (
            f"{match_id!r} is not a Match ID: one die is rolled and the other is "
            f"not: {first} and {second}"
        )
        raise InvalidMatchIdError(msg)
    return Dice(DIE_FACES[first - 1], DIE_FACES[second - 1])


def _owner(match_id: str, value: int) -> Side | None:
    """Return the cube's owner, or ``None`` while it is centred."""
    owner = _field(value, _OWNER)
    if owner == _CENTRED:
        return None
    if owner >= len(_PLAYERS):
        msg = (
            f"{match_id!r} is not a Match ID: the cube's owner is {owner}: a Match ID "
            "gives 0 (player 0, White), 1 (player 1, Black) or 3 (centred)"
        )
        raise InvalidMatchIdError(msg)
    return _PLAYERS[owner]


def _check_turn(match_id: str, value: int, game_state: int, dice: Dice | None) -> None:
    """Raise unless the offers, the dice and the turn suit the game state."""
    on_roll, turn = _field(value, _ON_ROLL), _field(value, _TURN)
    double, resignation = _field(value, _DOUBLE), _field(value, _RESIGNATION)
    if game_state == _NO_GAME:
        quiet = (double, resignation, on_roll, turn, _field(value, _CUBE))
        if any(quiet) or dice is not None or _field(value, _OWNER) != _CENTRED:
            msg = (
                f"{match_id!r} is not a Match ID: with no game (game state 0), the "
                "cube is centred at 1, player 0 is on roll and to act, and nothing is "
                "offered or rolled"
            )
            raise InvalidMatchIdError(msg)
    elif game_state == _GAME_OVER:
        if double or resignation or dice is not None or turn != on_roll:
            msg = (
                f"{match_id!r} is not a Match ID: a finished game (game state 2) has "
                "nothing offered or rolled, and the player on roll acts"
            )
            raise InvalidMatchIdError(msg)
    else:
        _check_offers(match_id, value, dice)


def _check_offers(match_id: str, value: int, dice: Dice | None) -> None:
    """Raise unless a game being played has at most one offer, answered in turn."""
    on_roll, turn = _field(value, _ON_ROLL), _field(value, _TURN)
    double, resignation = _field(value, _DOUBLE), _field(value, _RESIGNATION)
    if double and resignation:
        msg = (
            f"{match_id!r} is not a Match ID: a double and a resignation are offered "
            "at once"
        )
        raise InvalidMatchIdError(msg)
    if double and dice is not None:
        msg = (
            f"{match_id!r} is not a Match ID: a double is offered before rolling, so "
            f"there are no dice, not {dice.first} and {dice.second}"
        )
        raise InvalidMatchIdError(msg)
    if (double or resignation) and turn == on_roll:
        msg = (
            f"{match_id!r} is not a Match ID: player {on_roll}, on roll, has made an "
            f"offer, so player {1 - on_roll} must act to answer it, not player {turn}"
        )
        raise InvalidMatchIdError(msg)
    if not (double or resignation) and turn != on_roll:
        msg = (
            f"{match_id!r} is not a Match ID: with nothing offered, player {on_roll}, "
            f"on roll, must act, not player {turn}"
        )
        raise InvalidMatchIdError(msg)


def _settings(
    match_id: str, value: int, settings: MatchSettings | None
) -> MatchSettings:
    """Return the match's settings: the given ones, if they agree with the ID."""
    length = _field(value, _LENGTH) or None
    no_jacoby = _field(value, _NO_JACOBY)
    if length is not None and no_jacoby:
        msg = (
            f"{match_id!r} is not a Match ID: its Jacoby flag (bit 66) is set, but the "
            f"Jacoby rule only applies to money sessions, and this is a {length}-point "
            "match"
        )
        raise InvalidMatchIdError(msg)
    jacoby = length is None and not no_jacoby
    if settings is None:
        return MatchSettings(length=length, crawford=length is not None, jacoby=jacoby)
    if settings.length != length:
        msg = (
            f"{match_id!r} describes {_match(length)}, but the settings describe "
            f"{_match(settings.length)}"
        )
        raise InvalidMatchIdError(msg)
    if settings.jacoby != jacoby:
        uses = "uses" if jacoby else "does not use"
        do = "do not" if jacoby else "do"
        msg = f"{match_id!r} {uses} the Jacoby rule, but the settings {do}"
        raise InvalidMatchIdError(msg)
    return settings


def _match(length: int | None) -> str:
    """Name a match by its length: ``a 5-point match`` or ``a money session``."""
    return "a money session" if length is None else f"a {length}-point match"


def _phase(
    match_id: str,
    value: int,
    game_state: int,
    settings: MatchSettings,
    score: Score,
) -> tuple[Phase, Side | None]:
    """Return the phase and, once the match is over, its winner.

    A finished game ends the match when a side has reached the match's length.
    """
    if game_state == _NO_GAME:
        return Phase.GAME_OVER, None
    if game_state == _PLAYING:
        if _field(value, _DOUBLE):
            return Phase.CUBE_OFFERED, None
        if _field(value, _RESIGNATION):
            return Phase.RESIGN_OFFERED, None
        rolled = _field(value, _FIRST_DIE)
        return (Phase.AWAITING_PLAY if rolled else Phase.TURN_START), None
    length = settings.length
    winners = [
        side for side in _PLAYERS if length is not None and score.of(side) >= length
    ]
    if len(winners) > 1:
        msg = (
            f"{match_id!r} is not a Match ID: both sides have reached the match's "
            f"{length} points: White has {score.white} and Black {score.black}"
        )
        raise InvalidMatchIdError(msg)
    if winners:
        return Phase.MATCH_OVER, winners[0]
    return Phase.GAME_OVER, None


def _crawford(value: int, settings: MatchSettings, score: Score) -> CrawfordStatus:
    """Return the game's Crawford status: the flag, or else GNU Backgammon's inference.

    A game is the Crawford game when the flag says so. Otherwise, in a match of at
    least 2 points with the Crawford rule, a side with one point to go means the
    Crawford game has been played: the game is post-Crawford.
    """
    if _field(value, _CRAWFORD):
        return CrawfordStatus.CRAWFORD
    length = settings.length
    if (
        settings.crawford
        and length is not None
        and length > 1
        and length - 1 in (score.white, score.black)
    ):
        return CrawfordStatus.POST_CRAWFORD
    return CrawfordStatus.NONE


def _check_ranges(state: MatchState) -> None:
    """Raise unless the match's length, scores and cube fit their fields."""
    length = state.settings.length or 0
    if length > _LARGEST:
        msg = f"a Match ID holds a match length up to {_LARGEST} points, not {length}"
        raise InvalidMatchIdError(msg)
    for side in _PLAYERS:
        if state.score.of(side) > _LARGEST:
            msg = (
                f"a Match ID holds scores up to {_LARGEST} points, and "
                f"{side.name.title()} has {state.score.of(side)}"
            )
            raise InvalidMatchIdError(msg)
    if state.game is not None and state.game.cube.value > _LARGEST_CUBE:
        msg = (
            f"a Match ID holds a cube up to {_LARGEST_CUBE} (2 to the 15th), not "
            f"{state.game.cube.value}"
        )
        raise InvalidMatchIdError(msg)


def _game_state(state: MatchState) -> int:
    """Return the game state of ``state``: playing, a game over, or no game."""
    if state.phase in _IN_GAME:
        return _PLAYING
    return _NO_GAME if state.game is None else _GAME_OVER


# --------------------------------------------------------------------- base64


def _read(text: str, length: int, kind: str, error: type[InvalidValueError]) -> bytes:
    """Decode ``text`` as ``length`` characters of base64, or raise ``error``.

    :param text: The ID.
    :param length: The number of characters an ID of its kind has.
    :param kind: The kind of ID, for the messages.
    :param error: The error to raise.
    """
    if len(text) != length:
        msg = f"a {kind} has {length} characters, not {len(text)}: {text!r}"
        raise error(msg)
    for index, char in enumerate(text, start=1):
        if char not in _ALPHABET:
            msg = (
                f"{text!r} is not a {kind}: {char!r}, character {index}, is not a "
                "base64 character (A-Z, a-z, 0-9, + and /)"
            )
            raise error(msg)
    return base64.b64decode(text + "=" * (-length % 4), validate=True)


def _base64(data: bytes) -> str:
    """Write ``data`` in base64, without the ``=`` padding."""
    return base64.b64encode(data).decode("ascii").rstrip("=")
