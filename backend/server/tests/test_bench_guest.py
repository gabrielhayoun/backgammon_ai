"""The server benchmark's guest: its ids, its command mix and its answers (BG-75)."""

import json
import uuid
from pathlib import Path

import pytest

from backgammon_protocol import (
    DecisionRequiredMessage,
    HelloMessage,
    OfferDoubleMessage,
    ReadyMessage,
    RespondDoubleMessage,
    RespondResignMessage,
    RollMessage,
    SubmitPlayMessage,
    parse_client_message,
    parse_server_message,
)
from bench_guest import (
    CommandMix,
    Samples,
    choose,
    hello,
    new_command_id,
)

FIXTURES = (
    Path(__file__).parents[3] / "contracts" / "fixtures" / "protocol-messages.json"
)


def decisions(kind: str, *, offering_a_double: bool = False) -> DecisionRequiredMessage:
    """Return a decision of ``kind`` from the protocol's golden fixtures."""
    for fixture in json.loads(FIXTURES.read_text(encoding="utf-8"))["fixtures"]:
        value = fixture["value"]
        if (
            value.get("type") == "decision_required"
            and value["kind"] == kind
            and ("offer_double" in value["actions"]) == offering_a_double
        ):
            message = parse_server_message(json.dumps(value))
            assert isinstance(message, DecisionRequiredMessage)
            return message
    pytest.fail(f"no {kind} decision in the fixtures")


MIX = CommandMix()


def test_a_command_id_is_a_uuid_of_version_7_that_the_protocol_accepts() -> None:
    command_id = new_command_id()

    assert command_id.version == 7
    assert command_id.variant == uuid.RFC_4122
    assert RollMessage(type="roll", cmd_id=command_id, turn_id=1).cmd_id == command_id


def test_command_ids_are_distinct_and_ordered_by_their_time() -> None:
    ids = [new_command_id() for _ in range(50)]

    assert len(set(ids)) == 50
    assert [i.int >> 80 for i in ids] == sorted(i.int >> 80 for i in ids)


def test_hello_is_the_protocols_frame_for_the_last_seq() -> None:
    message = parse_client_message(hello(7))

    assert isinstance(message, HelloMessage)
    assert (message.protocol_version, message.last_seq) == (2, 7)


def test_the_mix_doubles_every_eighth_turn_and_repeats_every_tenth_command() -> None:
    assert [turn for turn in range(1, 25) if MIX.doubles(turn)] == [8, 16, 24]
    assert [count for count in range(1, 31) if MIX.repeats(count)] == [10, 20, 30]


def test_a_mix_can_turn_both_off() -> None:
    off = CommandMix(double_every=0, duplicate_every=0)

    assert not any(off.doubles(turn) for turn in range(100))
    assert not any(off.repeats(count) for count in range(100))


def test_a_turn_is_answered_with_a_roll() -> None:
    command = choose(decisions("turn"), turns=1, commands=0, mix=MIX)

    assert isinstance(command, RollMessage)


def test_a_turn_is_answered_with_a_double_on_every_eighth_when_it_may() -> None:
    allowed = decisions("turn", offering_a_double=True)

    assert isinstance(choose(allowed, turns=8, commands=0, mix=MIX), OfferDoubleMessage)
    assert isinstance(choose(allowed, turns=7, commands=0, mix=MIX), RollMessage)
    # Where the cube may not be turned the guest rolls, whatever the turn.
    assert isinstance(
        choose(decisions("turn"), turns=8, commands=0, mix=MIX), RollMessage
    )


def test_a_play_is_answered_with_a_leaf_that_rotates_with_the_commands() -> None:
    decision = decisions("play")
    assert decision.graph is not None
    leaves = [play.id for play in decision.graph.plays]

    chosen = [
        choose(decision, turns=1, commands=commands, mix=MIX)
        for commands in range(len(leaves) * 2)
    ]

    assert all(isinstance(command, SubmitPlayMessage) for command in chosen)
    assert [
        command.play_id for command in chosen if isinstance(command, SubmitPlayMessage)
    ] == (leaves * 2)


@pytest.mark.parametrize(
    ("kind", "answer"),
    [
        ("double", RespondDoubleMessage),
        ("resignation", RespondResignMessage),
        ("next_game", ReadyMessage),
    ],
)
def test_the_other_decisions_are_answered_so_that_a_match_never_stalls(
    kind: str, answer: type
) -> None:
    command = choose(decisions(kind), turns=1, commands=0, mix=MIX)

    assert isinstance(command, answer)
    assert command.turn_id == decisions(kind).turn_id
    if isinstance(command, RespondDoubleMessage):
        assert command.response == "take"
    if isinstance(command, RespondResignMessage):
        assert not command.accept


def test_the_samples_count_every_acknowledged_command_by_type() -> None:
    samples = Samples()
    samples.round_trips["roll"].extend([0.001, 0.002])
    samples.round_trips["duplicate"].append(0.001)

    assert samples.commands == 3
    assert sorted(samples.every_round_trip()) == [0.001, 0.001, 0.002]
    assert Samples().commands == 0
