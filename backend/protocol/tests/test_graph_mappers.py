"""Engine graphs to wire graphs (spec BG-19, U015, I004, Q007).

ADR-003's example, 6-1 from the opening position, is written out by hand; the ten
graphs of ``contracts/fixtures/play-graphs.json``, which BG-10 exports from the engine,
must be exactly what the mapper writes, since the protocol adopted their shape.
"""

import json
from pathlib import Path
from typing import Final

import pytest
from match_builders import DANCE, WHITE

from backgammon_engine import (
    Board,
    CheckerMove,
    Dice,
    Point,
    Side,
    play_graph,
    starting_board,
)
from backgammon_protocol.graph import (
    CheckerMoveView,
    GraphEdgeView,
    GraphNodeView,
    PlayGraphView,
    PlayView,
)
from backgammon_protocol.mappers import checker_move_view, play_graph_view

PLAY_GRAPHS: Final = (
    Path(__file__).resolve().parents[3] / "contracts" / "fixtures" / "play-graphs.json"
)

OPENING_6_1: Final = play_graph_view(
    play_graph(starting_board(), Side.WHITE, Dice(6, 1))
)


def edge(start: int, end: int, die: int, target: int) -> GraphEdgeView:
    """Write an edge that hits nothing."""
    return GraphEdgeView.model_validate(
        {"from": start, "to": end, "die": die, "hit": False, "target": target}
    )


def step(start: int, end: int, die: int) -> CheckerMoveView:
    """Write a move that hits nothing."""
    return CheckerMoveView.model_validate(
        {"from": start, "to": end, "die": die, "hit": False}
    )


def test_adr_003s_example_has_17_nodes_and_10_plays() -> None:
    assert len(OPENING_6_1.nodes) == 17
    assert len(OPENING_6_1.plays) == 10


def test_the_root_holds_both_dice_and_the_six_first_moves() -> None:
    assert OPENING_6_1.nodes[0] == GraphNodeView(
        id=0,
        dice_left=(6, 1),
        play_id=None,
        edges=(
            edge(24, 18, 6, 1),
            edge(24, 23, 1, 2),
            edge(13, 7, 6, 3),
            edge(8, 2, 6, 4),
            edge(8, 7, 1, 5),
            edge(6, 5, 1, 6),
        ),
    )


def test_after_24_18_the_one_is_left_to_play() -> None:
    assert OPENING_6_1.nodes[1] == GraphNodeView(
        id=1,
        dice_left=(1,),
        play_id=None,
        edges=(edge(24, 23, 1, 7), edge(8, 7, 1, 8), edge(6, 5, 1, 9)),
    )


def test_the_leaves_come_last_in_play_order() -> None:
    leaves = OPENING_6_1.nodes[7:]

    assert [leaf.id for leaf in leaves] == list(range(7, 17))
    assert [leaf.play_id for leaf in leaves] == list(range(10))
    assert all(leaf.edges == () and leaf.dice_left == () for leaf in leaves)


def test_play_5_is_13_7_8_7_the_play_both_orders_reach() -> None:
    assert OPENING_6_1.plays[5] == PlayView(id=5, moves=(step(13, 7, 6), step(8, 7, 1)))


def test_a_roll_with_no_move_is_a_single_leaf_and_the_empty_play() -> None:
    graph = play_graph_view(play_graph(DANCE, WHITE, Dice(6, 6)))

    assert graph == PlayGraphView(
        nodes=(GraphNodeView(id=0, dice_left=(), play_id=0, edges=()),),
        plays=(PlayView(id=0, moves=()),),
    )


def test_a_double_has_four_dice_left_at_its_root() -> None:
    graph = play_graph_view(play_graph(starting_board(), Side.WHITE, Dice(6, 6)))

    assert graph.nodes[0].dice_left == (6, 6, 6, 6)


def test_a_move_keeps_its_hit() -> None:
    hit = CheckerMove(from_point=Point(13), to_point=Point(9), die=4, hit=True)

    assert checker_move_view(hit).model_dump_json() == (
        '{"from":13,"to":9,"die":4,"hit":true}'
    )


def graph_fixtures() -> list[dict[str, object]]:
    """Return the fixtures of ``play-graphs.json``."""
    fixtures: list[dict[str, object]] = json.loads(
        PLAY_GRAPHS.read_text(encoding="utf-8")
    )["fixtures"]
    return fixtures


@pytest.mark.parametrize(
    "fixture", graph_fixtures(), ids=[str(item["id"]) for item in graph_fixtures()]
)
def test_each_bg_10_graph_is_a_protocol_graph_and_what_the_mapper_writes(
    fixture: dict[str, object],
) -> None:
    checkers = fixture["checkers"]
    dice = fixture["dice"]
    assert isinstance(checkers, dict)
    assert isinstance(dice, dict)
    board = Board(white=tuple(checkers["white"]), black=tuple(checkers["black"]))
    roll = Dice(*dice["values"])

    parsed = PlayGraphView.model_validate_json(json.dumps(fixture["graph"]))

    assert parsed == play_graph_view(play_graph(board, Side(dice["roller"]), roll))
