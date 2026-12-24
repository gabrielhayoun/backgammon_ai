"""Properties of the decision message, on positions Hypothesis draws.

Boards come from the engine tests' strategies (``strategies``), which also draw
variants with fewer than 15 checkers a side.
"""

import re
from typing import Final

import strategies
from ai_test_claude import play_request
from hypothesis import assume, given

from backgammon_ai.llm.prompt import decision_message
from backgammon_ai.notation import play_notation
from backgammon_engine import BAR, OFF, POINTS, Board, Dice, Side, opposite, pip_count

CHECKERS: Final = re.compile(
    r"(?P<whose>Your|Your opponent's) checkers: (?P<points>none|[0-9: ]+)\. "
    r"Bar: (?P<bar>\d+)\. Borne off: (?P<off>\d+)\. Pip count: (?P<pips>\d+)\."
)
"""A checkers line of the message."""


def points_listed(text: str) -> dict[int, int]:
    """Read ``24:2 13:5`` as ``{24: 2, 13: 5}``, in order; ``none`` as nothing."""
    if text == "none":
        return {}
    pairs = (pair.split(":") for pair in text.split())
    return {int(point): int(count) for point, count in pairs}


@given(position=strategies.positions(), dice=strategies.dice_rolls)
def test_every_play_is_listed_once_with_its_number_in_order(
    position: tuple[Board, Side], dice: Dice
) -> None:
    board, side = position
    request = play_request(board, side, dice)
    assume(len(request.plays) >= 2)

    lines = decision_message(request).splitlines()

    listed = lines[lines.index("Legal plays:") + 1 :]
    expected = [
        f"{play_id}: {play_notation(play)}"
        for play_id, play in enumerate(request.plays)
    ]
    assert listed == expected


@given(position=strategies.positions(), dice=strategies.dice_rolls)
def test_the_checkers_listed_are_the_boards_in_the_movers_numbering(
    position: tuple[Board, Side], dice: Dice
) -> None:
    board, side = position
    request = play_request(board, side, dice)
    assume(len(request.plays) >= 2)

    message = decision_message(request).splitlines()
    lines = [match for line in message if (match := CHECKERS.fullmatch(line))]

    assert [match["whose"] for match in lines] == ["Your", "Your opponent's"]
    for match, owner in zip(lines, (side, side.opponent), strict=True):
        counts = board.counts(owner)
        listed = points_listed(match["points"])
        on_points = {
            (point if owner is side else opposite(point)): counts[point]
            for point in POINTS
            if counts[point] > 0
        }
        assert listed == on_points
        assert list(listed) == sorted(listed, reverse=True)
        assert int(match["bar"]) == counts[BAR]
        assert int(match["off"]) == counts[OFF]
        assert int(match["pips"]) == pip_count(board, owner)
        total = sum(listed.values()) + counts[BAR] + counts[OFF]
        assert total == board.variant.checkers_per_side
