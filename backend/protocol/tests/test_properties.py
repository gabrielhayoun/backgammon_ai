"""The protocol's properties (spec BG-19, U020 to U023).

- Any message reads back from its own JSON, equal, and writes the same text again.
- A wire graph keeps every node, edge and play of the engine's graph, in order.
- Along random walks through a match, every event and state maps and reads back, and
  every decision lists exactly the command types the decider accepts.

The graph and walk properties are dearer than a round trip, so they run a fraction of
the active profile's examples, with no deadline: a double's graph can take tens of
milliseconds to build and map.
"""

import re
from typing import Final

from hypothesis import event, given, settings
from protocol_strategies import (
    accepted_types,
    client_messages,
    match_walks,
    server_messages,
)
from strategies import dice_rolls, positions

from backgammon_engine import (
    Board,
    Dice,
    Event,
    MatchState,
    Phase,
    Side,
    legal_plays,
    play_graph,
)
from backgammon_protocol.errors import NoDecisionError
from backgammon_protocol.graph import PlayGraphView
from backgammon_protocol.mappers import (
    decision_message,
    event_message,
    play_graph_view,
)
from backgammon_protocol.messages import (
    ClientMessage,
    ServerMessage,
    parse_client_message,
    parse_server_message,
)
from backgammon_protocol.vocabulary import DecisionKind

ACTIVE: Final = settings()
"""The loaded profile: 100 examples locally, 2,000 in CI, 100,000 at night."""

GRAPH_SETTINGS: Final = settings(
    max_examples=max(25, ACTIVE.max_examples // 4), deadline=None
)
WALK_SETTINGS: Final = settings(
    max_examples=max(10, ACTIVE.max_examples // 20), deadline=None
)

KIND_OF_PHASE: Final[dict[Phase, DecisionKind]] = {
    Phase.TURN_START: "turn",
    Phase.AWAITING_PLAY: "play",
    Phase.CUBE_OFFERED: "double",
    Phase.RESIGN_OFFERED: "resignation",
    Phase.GAME_OVER: "next_game",
}
"""The decision each phase waits for (spec BG-19, M008)."""

ANY_DICE: Final = Dice(2, 1)


def snake_case(name: str) -> str:
    """Write a class name in snake case: ``CubeOffered`` becomes ``cube_offered``."""
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


@given(client_messages)
def test_any_client_message_reads_back_from_its_own_json(
    message: ClientMessage,
) -> None:
    text = message.model_dump_json()

    parsed = parse_client_message(text)

    event(parsed.type)
    assert parsed == message
    assert parsed.model_dump_json() == text


@settings(deadline=None)
@given(server_messages)
def test_any_server_message_reads_back_from_its_own_json(
    message: ServerMessage,
) -> None:
    text = message.model_dump_json()

    parsed = parse_server_message(text)

    event(parsed.type)
    assert parsed == message
    assert parsed.model_dump_json() == text


@GRAPH_SETTINGS
@given(positions(), dice_rolls)
def test_a_wire_graph_keeps_every_node_edge_and_play_of_the_engines(
    position: tuple[Board, Side], dice: Dice
) -> None:
    board, side = position
    graph = play_graph(board, side, dice)

    view = play_graph_view(graph)

    event("a double" if dice.is_double else "not a double")
    assert [(node.id, node.dice_left, node.play_id) for node in view.nodes] == [
        (node.id, node.dice_left, node.play_id) for node in graph.nodes
    ]
    assert [
        [
            (edge.from_point, edge.to_point, edge.die, edge.hit, edge.target)
            for edge in node.edges
        ]
        for node in view.nodes
    ] == [
        [
            (
                edge.move.from_point,
                edge.move.to_point,
                edge.move.die,
                edge.move.hit,
                edge.target,
            )
            for edge in node.edges
        ]
        for node in graph.nodes
    ]
    assert [
        (
            play.id,
            [
                (move.from_point, move.to_point, move.die, move.hit)
                for move in play.moves
            ],
        )
        for play in view.plays
    ] == [
        (
            index,
            [
                (move.from_point, move.to_point, move.die, move.hit)
                for move in play.moves
            ],
        )
        for index, play in enumerate(graph.plays)
    ]
    assert PlayGraphView.model_validate_json(view.model_dump_json()) == view


@WALK_SETTINGS
@given(match_walks())
def test_along_a_match_every_event_state_and_decision_maps_and_reads_back(
    walk: list[tuple[Event, MatchState]],
) -> None:
    event(f"a walk of {min(len(walk), 40) // 10 * 10}+ events")
    for seq, (engine_event, state) in enumerate(walk, start=1):
        message = event_message(seq, engine_event, state)

        assert message.event.type == snake_case(type(engine_event).__name__)
        assert parse_server_message(message.model_dump_json()) == message
        for side in Side:
            check_decision(state, side, seq)


def check_decision(state: MatchState, side: Side, turn_id: int) -> None:
    """Check ``side``'s decision in ``state`` against what the decider accepts."""
    expected = accepted_types(state, side, ANY_DICE)
    try:
        decision = decision_message(state, side, turn_id=turn_id)
    except NoDecisionError:
        event(f"no decision in {state.phase.name}")
        assert expected == ()
        return
    event(f"a {decision.kind} decision")
    assert decision.actions == expected
    assert decision.kind == KIND_OF_PHASE[state.phase]
    assert (decision.graph is not None) == (state.phase is Phase.AWAITING_PLAY)
    if decision.graph is not None:
        assert state.game is not None
        assert state.game.dice is not None
        plays = legal_plays(state.game.board, side, state.game.dice)
        assert len(decision.graph.plays) == len(plays)
    assert parse_server_message(decision.model_dump_json()) == decision
