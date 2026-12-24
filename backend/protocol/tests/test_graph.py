"""The legal-move graph on the wire: BG-10's fixture shape (spec BG-19, M007, Q007).

The example is the graph of the golden ``maximum-dice-avoid-the-dead-end``, written by
hand as ``contracts/README.md`` shows it: White plays 6-5, 13/8 and 9/3 in either
order.
"""

import json

import pytest
from protocol_frames import DEAD_END_GRAPH, THIRTEEN_EIGHT, changed
from pydantic import ValidationError

from backgammon_engine import MAX_MOVES_PER_PLAY
from backgammon_protocol.graph import MAX_MOVES, CheckerMoveView, PlayGraphView


def test_a_graph_reads_and_writes_the_same_json() -> None:
    parsed = PlayGraphView.model_validate_json(json.dumps(DEAD_END_GRAPH))

    assert json.loads(parsed.model_dump_json()) == DEAD_END_GRAPH
    assert parsed.nodes[0].edges[1].from_point == 9
    assert parsed.nodes[3].play_id == 0


def test_a_move_is_read_and_written_with_from_and_to_only() -> None:
    move = CheckerMoveView.model_validate_json(json.dumps(THIRTEEN_EIGHT))

    assert (move.from_point, move.to_point) == (13, 8)
    assert move.model_dump_json() == '{"from":13,"to":8,"die":5,"hit":false}'
    with pytest.raises(ValidationError):
        CheckerMoveView.model_validate_json(
            '{"from_point": 13, "to_point": 8, "die": 5, "hit": false}'
        )


@pytest.mark.parametrize(
    ("key", "value"),
    [("from", 0), ("from", 26), ("to", 25), ("to", -1), ("die", 7), ("hit", 0)],
    ids=["from-off", "from-26", "to-bar", "to-negative", "die-7", "hit-not-boolean"],
)
def test_a_move_refuses_values_no_board_allows(key: str, value: object) -> None:
    with pytest.raises(ValidationError):
        CheckerMoveView.model_validate_json(
            json.dumps(changed(THIRTEEN_EIGHT, key, value))
        )


def test_a_play_has_at_most_the_engines_number_of_moves() -> None:
    assert MAX_MOVES == MAX_MOVES_PER_PLAY
    graph = changed(DEAD_END_GRAPH, "plays.0.moves", [THIRTEEN_EIGHT] * 5)

    with pytest.raises(ValidationError, match="at most 4"):
        PlayGraphView.model_validate_json(json.dumps(graph))


def test_a_node_has_at_most_four_dice_left() -> None:
    graph = changed(DEAD_END_GRAPH, "nodes.0.dice_left", [5] * 5)

    with pytest.raises(ValidationError, match="at most 4"):
        PlayGraphView.model_validate_json(json.dumps(graph))


@pytest.mark.parametrize("part", ["nodes", "plays"])
def test_a_graph_has_at_least_one_node_and_one_play(part: str) -> None:
    with pytest.raises(ValidationError, match="at least 1"):
        PlayGraphView.model_validate_json(json.dumps(changed(DEAD_END_GRAPH, part, [])))


def test_an_edge_names_the_node_it_leads_to() -> None:
    edge = {**THIRTEEN_EIGHT}
    graph = changed(DEAD_END_GRAPH, "nodes.2.edges", [edge])

    with pytest.raises(ValidationError, match="target"):
        PlayGraphView.model_validate_json(json.dumps(graph))
