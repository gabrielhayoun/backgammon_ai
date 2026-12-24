"""Properties of the move generators over generated positions (Y414).

The tickets ask for four: every play uses the maximal number of dice, the higher-die
rule, bar first, and mirror symmetry. The others make the generators trustworthy:
their plays are sequences of legal moves (soundness), every way of playing the roll
that follows the dice rules ends where one of their plays ends (completeness),
checkers and pips add up, the plays end in different positions, and neither the side
nor the order of the dice changes anything.

Each property checks every generator in :data:`GENERATORS`, the reference and the
fast one, on the example it draws: drawing the example is most of a property's cost,
so checking both costs little more than checking one (spec BG-9, Q009). The
differential property, which asserts that the two return exactly the same plays, is
in ``test_fast_plays.py``.

The checks use only :func:`legal_moves` and :func:`apply_move`, never a generator's
own search, and ``most_dice`` finds by brute force how many dice a roll allows. The
number of examples comes from the active Hypothesis profile (see
``backend/conftest.py``).
"""

from collections.abc import Callable, Iterator
from typing import Final

from hypothesis import event, given
from hypothesis import strategies as st
from strategies import (
    dice_rolls,
    non_double_rolls,
    one_die_positions,
    positions,
    with_rolls,
)

from backgammon_engine.board import Board, flip, pip_count
from backgammon_engine.dice import Dice, DieFace
from backgammon_engine.keys import position_key
from backgammon_engine.movegen import (
    apply_move,
    apply_play,
    legal_moves,
    legal_plays,
    reference_plays,
)
from backgammon_engine.play import CheckerMove, Play
from backgammon_engine.points import BAR, OFF
from backgammon_engine.side import Side

type Position = tuple[Board, Side]
type Scenario = tuple[Board, Side, Dice]
type Generator = Callable[[Board, Side, Dice], tuple[Play, ...]]

GENERATORS: Final[dict[str, Generator]] = {
    "reference": reference_plays,
    "fast": legal_plays,
}
"""Every move generator, by the name a failing assertion shows."""


def every_play(board: Board, side: Side, dice: Dice) -> Iterator[tuple[str, Play]]:
    """Yield each play of each generator for one roll, with the generator's name."""
    for name, generator in GENERATORS.items():
        for play in generator(board, side, dice):
            yield name, play


def dice_to_play(dice: Dice) -> tuple[DieFace, ...]:
    """Return the dice a roll gives to play: the two dice, or four times a double."""
    if dice.is_double:
        return (dice.first,) * 4
    return (dice.first, dice.second)


def die_orders(dice: Dice) -> list[tuple[DieFace, ...]]:
    """Return the orders in which a roll's dice may be played."""
    if dice.is_double:
        return [dice_to_play(dice)]
    return [(dice.first, dice.second), (dice.second, dice.first)]


def all_off(board: Board, side: Side) -> bool:
    """Tell whether ``side`` has borne off every checker."""
    return board.counts(side)[OFF] == board.variant.checkers_per_side


def most_dice(board: Board, side: Side, dice_left: tuple[DieFace, ...]) -> int:
    """Return how many of ``dice_left`` can be played, in the best order.

    A brute-force search over single moves. Once every checker is off, the game is
    over and every die left counts as played, as the rules say.
    """
    if all_off(board, side):
        return len(dice_left)
    best = 0
    for die in dict.fromkeys(dice_left):
        rest = list(dice_left)
        rest.remove(die)
        for move in legal_moves(board, side, die):
            after = apply_move(board, side, move)
            best = max(best, 1 + most_dice(after, side, tuple(rest)))
            if best == len(dice_left):
                return best
    return best


def dice_used(board: Board, side: Side, play: Play, dice: Dice) -> int:
    """Return how many dice a play uses; bearing off the last checker uses them all."""
    if all_off(apply_play(board, side, play), side):
        return len(dice_to_play(dice))
    return len(play.moves)


def higher_and_lower(dice: Dice) -> tuple[DieFace, DieFace]:
    """Return the two dice of a roll, the higher first."""
    if dice.first > dice.second:
        return dice.first, dice.second
    return dice.second, dice.first


# ------------------------------------------------------- soundness and completeness


@given(positions(), dice_rolls)
def test_every_play_is_a_sequence_of_legal_moves_with_the_rolled_dice(
    position: Position, dice: Dice
) -> None:
    board, side = position
    for name, play in every_play(board, side, dice):
        dice_left = list(dice_to_play(dice))
        current = board
        for move in play.moves:
            assert move in legal_moves(current, side, move.die), name
            assert move.die in dice_left, name
            dice_left.remove(move.die)
            current = apply_move(current, side, move)


@given(positions(), dice_rolls, st.data())
def test_every_way_to_play_the_roll_by_the_rules_ends_where_a_play_ends(
    position: Position, dice: Dice, data: st.DataObject
) -> None:
    board, side = position
    order = data.draw(st.sampled_from(die_orders(dice)), label="order of the dice")
    current = board
    played: list[CheckerMove] = []
    for die in order:
        options = legal_moves(current, side, die)
        if not options:
            break
        move = data.draw(st.sampled_from(options), label="move")
        played.append(move)
        current = apply_move(current, side, move)
    walk = Play(tuple(played))
    most = most_dice(board, side, dice_to_play(dice))
    follows_the_rules = dice_used(board, side, walk, dice) == most
    if follows_the_rules and most == 1 and not dice.is_double:
        higher, _ = higher_and_lower(dice)
        follows_the_rules = played[0].die == higher or not legal_moves(
            board, side, higher
        )
    event("follows the dice rules" if follows_the_rules else "breaks a dice rule")

    if follows_the_rules:
        for name, generator in GENERATORS.items():
            plays = generator(board, side, dice)
            assert current in {apply_play(board, side, play) for play in plays}, name


# ------------------------------------------------------------ the rules of the roll


@given(st.one_of(with_rolls(dice_rolls), one_die_positions()))
def test_maximal_dice_every_play_uses_as_many_dice_as_possible(
    scenario: Scenario,
) -> None:
    board, side, dice = scenario
    most = most_dice(board, side, dice_to_play(dice))
    event(f"at most {most} dice can be played")

    for name, play in every_play(board, side, dice):
        assert dice_used(board, side, play, dice) == most, name


@given(st.one_of(with_rolls(non_double_rolls), one_die_positions()))
def test_higher_die_when_only_one_die_can_be_used_the_higher_is_played(
    scenario: Scenario,
) -> None:
    board, side, dice = scenario
    if most_dice(board, side, dice_to_play(dice)) != 1:
        event("both dice or none can be used")
        return
    higher, lower = higher_and_lower(dice)
    die = higher if legal_moves(board, side, higher) else lower
    event("the higher die" if die == higher else "only the lower die can move")
    expected = {apply_move(board, side, move) for move in legal_moves(board, side, die)}

    for name, generator in GENERATORS.items():
        plays = generator(board, side, dice)
        dice_played = [tuple(move.die for move in play.moves) for play in plays]

        assert dice_played == [(die,)] * len(plays), name
        assert {apply_play(board, side, play) for play in plays} == expected, name


@given(positions(), dice_rolls)
def test_bar_first_no_other_checker_moves_while_one_is_on_the_bar(
    position: Position, dice: Dice
) -> None:
    board, side = position
    on_bar = board.counts(side)[BAR]
    event("checkers on the bar" if on_bar else "no checker on the bar")

    for name, play in every_play(board, side, dice):
        entering = tuple(move for move in play.moves if move.from_point == BAR)
        assert len(entering) == min(on_bar, len(play.moves)), name
        assert play.moves[: len(entering)] == entering, name


# ------------------------------------------------------------ checkers and pips


@given(positions(), dice_rolls)
def test_conservation_every_play_keeps_every_checker(
    position: Position, dice: Dice
) -> None:
    board, side = position
    for name, play in every_play(board, side, dice):
        after = apply_play(board, side, play)
        borne_off = sum(1 for move in play.moves if move.to_point == OFF)
        hits = sum(1 for move in play.moves if move.hit)
        event("bears off" if borne_off else "no bear-off")
        event("hits" if hits else "no hit")

        for each in Side:
            assert sum(after.counts(each)) == board.variant.checkers_per_side, name
        assert after.counts(side)[OFF] == board.counts(side)[OFF] + borne_off, name
        assert after.counts(side.opponent)[BAR] == (
            board.counts(side.opponent)[BAR] + hits
        ), name


@given(positions(), dice_rolls)
def test_pip_arithmetic_a_play_saves_its_distance_and_its_hits_cost_their_points(
    position: Position, dice: Dice
) -> None:
    board, side = position
    for name, play in every_play(board, side, dice):
        after = apply_play(board, side, play)
        distance = sum(move.from_point - move.to_point for move in play.moves)
        sent_back = sum(move.to_point for move in play.moves if move.hit)

        assert pip_count(after, side) == pip_count(board, side) - distance, name
        assert pip_count(after, side.opponent) == (
            pip_count(board, side.opponent) + sent_back
        ), name


# ------------------------------------------------------------ one play per position


@given(positions(), dice_rolls)
def test_the_plays_end_in_different_positions(position: Position, dice: Dice) -> None:
    board, side = position
    for name, generator in GENERATORS.items():
        plays = generator(board, side, dice)
        keys = {position_key(apply_play(board, side, play), side) for play in plays}
        event("several plays" if len(plays) > 1 else "one play")

        assert len(keys) == len(plays) >= 1, name


# ------------------------------------------------------------ symmetry


@given(positions(), dice_rolls)
def test_mirror_symmetry_the_other_side_gets_the_same_plays_on_the_flipped_board(
    position: Position, dice: Dice
) -> None:
    board, side = position
    for name, generator in GENERATORS.items():
        mirrored = generator(flip(board), side.opponent, dice)

        assert mirrored == generator(board, side, dice), name


@given(positions(), dice_rolls)
def test_the_order_of_the_dice_changes_nothing(position: Position, dice: Dice) -> None:
    board, side = position
    swapped = Dice(dice.second, dice.first)
    for name, generator in GENERATORS.items():
        assert generator(board, side, swapped) == generator(board, side, dice), name
