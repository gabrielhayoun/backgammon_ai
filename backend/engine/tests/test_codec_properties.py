"""Round-trip properties of the GNU Backgammon codecs (spec BG-11, Q005).

Each codec has two properties:

- a value encodes to an ID that decodes back to the value, for every value the format
  can hold;
- an ID that the decoder accepts encodes back to itself, for any string at all: the
  decoders are strict, so they must refuse every string they could not write.

For the second property, the strings are of two kinds: random ones (random characters
for a Position ID, random field values for a Match ID), and every string one bit away
from a valid ID, padding bits included.

The codecs are small bijections, and drawing boards and states costs more than coding
them, so these tests run a quarter of the profile's examples (at least 100), and the
tests that decode every string one bit away from an ID, 72 or 84 per example, a
twentieth (spec BG-11, Q014).
"""

import base64
import string
from typing import Final

from hypothesis import event, given, settings
from hypothesis import strategies as st
from match_builders import position_id_of
from strategies import any_variant, boards, dice_rolls, sides

from backgammon_engine.board import Board
from backgammon_engine.codecs import (
    decode_match_id,
    decode_position_id,
    encode_match_id,
    encode_position_id,
)
from backgammon_engine.cube import Cube
from backgammon_engine.dice import Dice
from backgammon_engine.errors import InvalidMatchIdError, InvalidPositionIdError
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

ALPHABET: Final = string.ascii_uppercase + string.ascii_lowercase + string.digits + "+/"
"""The 64 base64 characters, in the order of their values."""

PROFILE_EXAMPLES: Final = settings().max_examples
"""The active Hypothesis profile's examples per property (see ``conftest.py``)."""

A_QUARTER: Final = settings(max_examples=max(100, PROFILE_EXAMPLES // 4))
"""For the round trips: a quarter of the profile's examples, at least 100."""

EVERY_FLIP: Final = settings(max_examples=max(10, PROFILE_EXAMPLES // 20))
"""For the tests that try every bit flip of an ID: a twentieth of the examples."""

A_POSITION_ID: Final = "sGfwATDgc/ABMA"
"""A valid Position ID, for Match IDs whose fields are random: White has opened 3-1."""

# --------------------------------------------------------------------- strategies


def flip_bit(position_id: str, bit: int) -> str:
    """Return ``position_id`` with one of its 84 bits flipped, padding bits included.

    Bit ``i`` is the ``i % 6``-th highest bit of character ``i // 6``.
    """
    index, shift = divmod(bit, 6)
    value = ALPHABET.index(position_id[index]) ^ (1 << (5 - shift))
    return position_id[:index] + ALPHABET[value] + position_id[index + 1 :]


@st.composite
def position_id_texts(draw: st.DrawFn) -> tuple[str, Variant]:
    """Draw a 14-character string to decode, and the variant to decode it with.

    Half of the strings are random; the others are the ID of a random board with one
    character replaced.
    """
    if draw(st.booleans()):
        text = draw(st.text(alphabet=ALPHABET, min_size=14, max_size=14))
        return text, STANDARD
    board = draw(boards())
    position_id = encode_position_id(board, draw(sides))
    index = draw(st.integers(min_value=0, max_value=13))
    char = draw(st.sampled_from(ALPHABET))
    return position_id[:index] + char + position_id[index + 1 :], board.variant


LONGEST: Final = 32767
"""The largest match length or score a Match ID holds."""

CUBES: Final = tuple(1 << power for power in range(16))
"""Every cube a Match ID holds: 1 to 32768."""

LENGTHS: Final = (5, 3, 2, 7, 25, 1, LONGEST)
"""Match lengths to draw: short and long ones, one-point matches, the longest.
Hypothesis favours the first entries of a sample, so the usual lengths come first."""


@st.composite
def match_settings(draw: st.DrawFn) -> MatchSettings:
    """Draw a match (two times in three) or a money session, with any rules, maximum
    cube and variant; matches use the Crawford rule two times in three."""
    max_cube = draw(st.sampled_from(CUBES))
    variant = draw(any_variant)
    if draw(st.sampled_from(("match", "match", "money"))) == "money":
        return MatchSettings(
            length=None,
            crawford=False,
            jacoby=draw(st.booleans()),
            max_cube=max_cube,
            variant=variant,
        )
    return MatchSettings(
        length=draw(st.sampled_from(LENGTHS)),
        crawford=draw(st.sampled_from((True, True, False))),
        jacoby=False,
        max_cube=max_cube,
        variant=variant,
    )


def inferred(settings: MatchSettings, score: Score) -> CrawfordStatus:
    """The status a Match ID without the Crawford flag gives (spec BG-11, L006)."""
    length = settings.length
    if (
        settings.crawford
        and length is not None
        and length > 1
        and length - 1 in (score.white, score.black)
    ):
        return CrawfordStatus.POST_CRAWFORD
    return CrawfordStatus.NONE


def points(
    settings: MatchSettings, low: int = 0, high: int = LONGEST
) -> st.SearchStrategy[int]:
    """Draw a score from ``low`` to ``high``, two times in three near the match's end.

    Scores of ``length - 1`` decide the Crawford statuses, so they must come up often.
    """
    length = settings.length or 0
    candidates = (length - 1, length - 2, length, low, high)
    near = [
        score
        for index, score in enumerate(candidates)
        if low <= score <= high and score not in candidates[:index]
    ]
    return st.one_of(
        st.sampled_from(near),
        st.sampled_from(near),
        st.integers(min_value=low, max_value=high),
    )


@st.composite
def scores_for(
    draw: st.DrawFn, settings: MatchSettings, phase: Phase, has_game: bool
) -> tuple[Score, Side | None]:
    """Draw a score that the phase allows, and the winner of a finished match.

    A finished game leaves both sides below the length; a finished match has exactly
    one side at or past it. Anything goes otherwise.
    """
    length = settings.length
    if phase is Phase.MATCH_OVER:
        assert length is not None
        winner = draw(sides)
        won = draw(points(settings, low=length))
        lost = draw(points(settings, high=length - 1))
        white, black = (won, lost) if winner is Side.WHITE else (lost, won)
        return Score(white=white, black=black), winner
    if phase is Phase.GAME_OVER and has_game and length is not None:
        below = points(settings, high=length - 1)
        return Score(white=draw(below), black=draw(below)), None
    return Score(white=draw(points(settings)), black=draw(points(settings))), None


@st.composite
def representable_states(draw: st.DrawFn) -> MatchState:
    """Draw a match state that its GNU Backgammon IDs give back (spec BG-11, M005).

    Every phase, with a game where the phase needs one (and sometimes between games),
    any cube within the maximum, dice where the phase has them, and the Crawford
    status the flag and the score give.
    """
    settings = draw(match_settings())
    phase = draw(
        st.sampled_from(
            [
                phase
                for phase in Phase
                if settings.length is not None or phase is not Phase.MATCH_OVER
            ]
        )
    )
    has_game = phase is not Phase.GAME_OVER or draw(st.booleans())
    score, winner = draw(scores_for(settings, phase, has_game))
    crawford = inferred(settings, score)
    if settings.crawford and draw(st.sampled_from((False, False, True))):
        crawford = CrawfordStatus.CRAWFORD
    game = None
    if has_game:
        cube = Cube()
        if crawford is not CrawfordStatus.CRAWFORD:
            value = draw(
                st.sampled_from([cube for cube in CUBES if cube <= settings.max_cube])
            )
            cube = Cube(value=value, owner=draw(st.sampled_from((None, *Side))))
        dice: Dice | None = None
        if phase is Phase.AWAITING_PLAY:
            dice = draw(dice_rolls)
        elif phase is Phase.RESIGN_OFFERED:
            dice = draw(st.none() | dice_rolls)
        game = GameState(
            board=draw(boards(st.just(settings.variant))),
            turn=draw(sides),
            cube=cube,
            dice=dice,
        )
    event(f"phase: {phase.name}{'' if has_game else ', no game'}")
    event(f"crawford: {crawford.name}")
    return MatchState(
        settings=settings,
        phase=phase,
        score=score,
        game=game,
        game_number=draw(st.integers(min_value=0, max_value=1_000)),
        crawford=crawford,
        resignation=(
            draw(st.sampled_from(WinLevel)) if phase is Phase.RESIGN_OFFERED else None
        ),
        winner=winner,
    )


def flip_match_bit(match_id: str, bit: int) -> str:
    """Return ``match_id`` with one of its 72 bits flipped, counted from bit 0.

    Bit ``i`` is bit ``i % 8`` of byte ``i // 8``, as GNU Backgammon packs them.
    """
    value = int.from_bytes(base64.b64decode(match_id), "little") ^ (1 << bit)
    return base64.b64encode(value.to_bytes(9, "little")).decode("ascii")


FIELD_WIDTHS: Final = (4, 2, 1, 1, 3, 1, 1, 2, 3, 3, 15, 15, 15, 1, 5)
"""The widths of the Match ID's fields, in order: every one of its 72 bits."""


@st.composite
def match_id_fields(draw: st.DrawFn) -> str:
    """Draw a Match ID whose every field takes any value of its width.

    Small values, which are the valid ones for most fields, come up most often.
    """
    value, offset = 0, 0
    for width in FIELD_WIDTHS:
        top = (1 << width) - 1
        number = draw(st.integers(min_value=0, max_value=min(top, 7)) | st.just(top))
        value |= number << offset
        offset += width
    return base64.b64encode(value.to_bytes(9, "little")).decode("ascii")


def check_match_id(
    match_id: str,
    position_id: str | None,
    match_settings: MatchSettings | None,
    game_number: int | None,
) -> bool:
    """Decode ``match_id``; if it is accepted, check it encodes back to itself.

    :return: Whether the decoder accepted it.
    """
    try:
        state = decode_match_id(
            match_id, position_id, settings=match_settings, game_number=game_number
        )
    except (InvalidMatchIdError, InvalidPositionIdError):
        return False
    assert encode_match_id(state) == match_id, (match_id, state)
    if state.game is not None:
        assert encode_position_id(state.game.board, state.game.turn) == position_id
    return True


# --------------------------------------------------------------------- Position ID


@A_QUARTER
@given(boards(), sides)
def test_a_position_id_decodes_back_to_its_board(board: Board, side: Side) -> None:
    position_id = encode_position_id(board, side)

    assert len(position_id) == 14
    assert decode_position_id(position_id, side, board.variant) == board


def check_position_id(text: str, side: Side, variant: Variant) -> bool:
    """Decode ``text``; if it is accepted, check it encodes back to itself.

    :return: Whether the decoder accepted it.
    """
    try:
        board = decode_position_id(text, side, variant)
    except InvalidPositionIdError:
        return False
    assert encode_position_id(board, side) == text, text
    return True


@A_QUARTER
@given(position_id_texts(), sides)
def test_a_position_id_the_decoder_accepts_encodes_back_to_itself(
    drawn: tuple[str, Variant], side: Side
) -> None:
    text, variant = drawn

    event("accepted" if check_position_id(text, side, variant) else "refused")


@EVERY_FLIP
@given(boards(), sides)
def test_every_string_one_bit_from_a_position_id_is_refused_or_encodes_back(
    board: Board, side: Side
) -> None:
    position_id = encode_position_id(board, side)

    accepted = sum(
        check_position_id(flip_bit(position_id, bit), side, board.variant)
        for bit in range(84)
    )

    event(f"flips accepted: {accepted // 10 * 10}+")


# --------------------------------------------------------------------- Match ID


@A_QUARTER
@given(representable_states())
def test_a_representable_match_state_decodes_back_from_its_ids(
    state: MatchState,
) -> None:
    match_id = encode_match_id(state)

    decoded = decode_match_id(
        match_id,
        position_id_of(state),
        settings=state.settings,
        game_number=state.game_number,
    )

    assert len(match_id) == 12
    assert decoded == state


@A_QUARTER
@given(match_id_fields())
def test_a_match_id_with_random_fields_is_refused_or_encodes_back(
    match_id: str,
) -> None:
    accepted = check_match_id(match_id, A_POSITION_ID, None, None)

    event("accepted" if accepted else "refused")


@EVERY_FLIP
@given(representable_states(), st.booleans())
def test_every_string_one_bit_from_a_match_id_is_refused_or_encodes_back(
    state: MatchState, with_settings: bool
) -> None:
    match_id = encode_match_id(state)
    match_settings = state.settings if with_settings else None

    accepted = sum(
        check_match_id(
            flip_match_bit(match_id, bit),
            position_id_of(state),
            match_settings,
            state.game_number,
        )
        for bit in range(72)
    )

    event(f"flips accepted: {accepted // 10 * 10}+")
