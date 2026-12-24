"""The transition table of the match decider, and the state diagram it generates."""

from collections import Counter
from typing import get_args

import pytest

from backgammon_engine.match.commands import (
    AcceptResignation,
    Command,
    CreateMatch,
    DropDouble,
    Forfeit,
    OfferDouble,
    OfferResignation,
    RejectResignation,
    Roll,
    StartGame,
    SubmitPlay,
    TakeDouble,
)
from backgammon_engine.match.events import (
    Event,
    GameWon,
    MatchForfeited,
    MatchWon,
)
from backgammon_engine.match.transitions import (
    TRANSITIONS,
    Transition,
    accepted_commands,
    command_name,
    state_diagram,
)
from backgammon_engine.state import Phase

ACCEPTED: list[tuple[Phase | None, set[type[Command]]]] = [
    (None, {CreateMatch}),
    (Phase.GAME_OVER, {StartGame, Forfeit}),
    (Phase.TURN_START, {Roll, OfferDouble, OfferResignation, Forfeit}),
    (Phase.AWAITING_PLAY, {SubmitPlay, OfferResignation, Forfeit}),
    (Phase.CUBE_OFFERED, {TakeDouble, DropDouble, Forfeit}),
    (Phase.RESIGN_OFFERED, {AcceptResignation, RejectResignation, Forfeit}),
    (Phase.MATCH_OVER, set()),
]

DIAGRAM = """\
stateDiagram-v2
    [*] --> GAME_OVER: create_match
    GAME_OVER --> GAME_OVER: start_game (a tie)
    GAME_OVER --> AWAITING_PLAY: start_game
    GAME_OVER --> TURN_START: start_game (no legal play)
    GAME_OVER --> MATCH_OVER: forfeit
    TURN_START --> AWAITING_PLAY: roll
    TURN_START --> TURN_START: roll (no legal play)
    TURN_START --> CUBE_OFFERED: offer_double
    TURN_START --> RESIGN_OFFERED: offer_resignation
    TURN_START --> MATCH_OVER: forfeit
    AWAITING_PLAY --> TURN_START: submit_play
    AWAITING_PLAY --> GAME_OVER: submit_play (last checker off)
    AWAITING_PLAY --> MATCH_OVER: submit_play (match won) or forfeit
    AWAITING_PLAY --> RESIGN_OFFERED: offer_resignation
    CUBE_OFFERED --> TURN_START: take_double
    CUBE_OFFERED --> GAME_OVER: drop_double
    CUBE_OFFERED --> MATCH_OVER: drop_double (match won) or forfeit
    RESIGN_OFFERED --> GAME_OVER: accept_resignation
    RESIGN_OFFERED --> MATCH_OVER: accept_resignation (match won) or forfeit
    RESIGN_OFFERED --> TURN_START: reject_resignation (offered before rolling)
    RESIGN_OFFERED --> AWAITING_PLAY: reject_resignation (offered after rolling)
    MATCH_OVER --> [*]"""


def test_the_table_has_the_twenty_four_transitions_of_the_spec() -> None:
    assert len(TRANSITIONS) == 24
    assert all(isinstance(row, Transition) for row in TRANSITIONS)


@pytest.mark.parametrize(("phase", "commands"), ACCEPTED)
def test_each_phase_accepts_exactly_its_commands(
    phase: Phase | None, commands: set[type[Command]]
) -> None:
    assert accepted_commands(phase) == commands


def test_either_side_may_forfeit_until_the_match_is_over() -> None:
    open_phases = [phase for phase in Phase if phase is not Phase.MATCH_OVER]

    assert all(Forfeit in accepted_commands(phase) for phase in open_phases)
    assert not accepted_commands(Phase.MATCH_OVER)


def test_rows_of_the_same_phase_and_command_say_when_each_applies() -> None:
    cases = Counter((row.phase, row.command, row.case) for row in TRANSITIONS)

    # At most one row of a phase and a command has no case: the usual outcome.
    assert max(cases.values()) == 1


def test_every_command_and_every_event_appears_in_the_table() -> None:
    commands = {row.command for row in TRANSITIONS}
    events = {event for row in TRANSITIONS for event in row.events}

    assert commands == set(get_args(Command.__value__))
    assert events == set(get_args(Event.__value__))


def test_a_match_is_over_exactly_when_won_or_forfeited() -> None:
    for row in TRANSITIONS:
        ends = row.events[-1] in {MatchWon, MatchForfeited}
        assert ends == (row.next_phase is Phase.MATCH_OVER), row
        if MatchWon in row.events:
            assert row.events[-2:] == (GameWon, MatchWon), row


@pytest.mark.parametrize(
    ("command", "name"),
    [
        (CreateMatch, "create_match"),
        (Roll, "roll"),
        (SubmitPlay, "submit_play"),
        (OfferDouble, "offer_double"),
        (AcceptResignation, "accept_resignation"),
    ],
)
def test_a_command_is_named_in_snake_case(command: type[Command], name: str) -> None:
    assert command_name(command) == name


def test_the_state_diagram_has_one_edge_per_pair_of_phases() -> None:
    assert state_diagram() == DIAGRAM
