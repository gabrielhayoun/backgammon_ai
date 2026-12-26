"""The network bots' analysis: their own numbers in a fixed template (spec BG-66, U004).

The seat wraps a scripted agent over a fake analyser: the chances it says are those of
the bot's side in the position its play leaves, the play stands as it was, and nothing
the network does ever costs the seat its decision.
"""

import logging
from collections.abc import Sequence
from dataclasses import replace
from typing import Final, override

import pytest
from ai_test_claude import ARENA, play_request, request_for
from ai_test_matches import single_play
from server_builders import run_async
from server_fakes import RecordingAnalyser

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import Action, Comment, Decision, DecisionRequest
from backgammon_ai.pool import PolicyPool
from backgammon_engine import (
    Dice,
    GameState,
    MatchDecider,
    MatchState,
    Phase,
    PlayId,
    Side,
    SubmitPlay,
    starting_board,
)
from backgammon_server.application import (
    AnalysisPosition,
    PositionAnalyser,
    PositionAnalysis,
    SeatOptions,
    analysis_line,
    is_plain,
)
from backgammon_server.infrastructure.catalogue import BotTuning, ladder_entries
from backgammon_server.infrastructure.commentary import AnalysingSeat, with_analysis

NAME: Final = "TD 2-ply"
OPENING: Final = play_request(starting_board(), Side.WHITE, Dice(3, 1))
"""White's opening 3-1: a real choice among 16 plays."""

ROLL: Final = request_for(
    MatchState(
        settings=ARENA,
        phase=Phase.TURN_START,
        game=GameState(board=starting_board(), turn=Side.WHITE),
        game_number=1,
    )
)
"""A roll that the cube cannot turn into a double."""

PLAY: Final = Decision(action=Action.PLAY, play_id=PlayId(5))


class Scripted(Agent):
    """Decides what it is told, and writes the requests down."""

    def __init__(self, decision: Decision) -> None:
        self.decision = decision
        self.requests: list[DecisionRequest] = []

    @override
    async def decide(self, request: DecisionRequest) -> Decision:
        self.requests.append(request)
        return self.decision


class Raising(PositionAnalyser):
    """An analyser that fails, as no port should but a bug might."""

    async def analyse(
        self,
        positions: Sequence[AnalysisPosition],  # noqa: ARG002 (the port's signature)
    ) -> tuple[PositionAnalysis, ...] | None:
        msg = "the network fell over"
        raise RuntimeError(msg)


def position_after(request: DecisionRequest, decision: Decision) -> AnalysisPosition:
    """The position the play leaves, as the engine's decider has it."""
    assert decision.play_id is not None
    decider = MatchDecider()
    state = decider.fold(
        decider.decide(
            request.state, SubmitPlay(side=request.side, play_id=decision.play_id)
        ),
        request.state,
    )
    assert state.game is not None
    return AnalysisPosition(board=state.game.board, on_roll=state.game.turn)


@run_async
async def test_a_play_comes_with_the_bots_own_chances_in_the_position_it_leaves() -> (
    None
):
    analyser = RecordingAnalyser()
    seat = AnalysingSeat(Scripted(PLAY), analyser=analyser, name=NAME)

    decision = await seat.decide(OPENING)

    position = position_after(OPENING, PLAY)
    assert position.on_roll is Side.BLACK
    assert analyser.calls == [(position,)]
    line = analysis_line(NAME, analyser.chances(position).of(Side.WHITE))
    assert decision == replace(PLAY, comment=Comment(kind="analysis", text=line))
    assert is_plain(line)
    assert line.startswith("TD 2-ply: wins ")


@run_async
async def test_the_bot_speaks_for_its_own_side_whichever_it_plays() -> None:
    analyser = RecordingAnalyser()
    request = play_request(starting_board(), Side.BLACK, Dice(3, 1))
    seat = AnalysingSeat(Scripted(PLAY), analyser=analyser, name=NAME)

    decision = await seat.decide(request)

    (position,) = analyser.calls[0]
    assert position.on_roll is Side.WHITE
    chances = analyser.chances(position).of(Side.BLACK)
    assert decision.comment == Comment(
        kind="analysis", text=analysis_line(NAME, chances)
    )


@run_async
async def test_the_play_is_the_agents_and_only_its_comment_is_added() -> None:
    agent = Scripted(PLAY)
    seat = AnalysingSeat(agent, analyser=RecordingAnalyser(), name=NAME)

    decision = await seat.decide(OPENING)

    assert (decision.action, decision.play_id) == (Action.PLAY, PlayId(5))
    assert agent.requests == [OPENING]


@run_async
async def test_a_decision_that_is_not_a_play_says_nothing_and_asks_nothing() -> None:
    analyser = RecordingAnalyser()
    roll = Decision(action=Action.ROLL)
    seat = AnalysingSeat(Scripted(roll), analyser=analyser, name=NAME)

    decision = await seat.decide(ROLL)

    assert decision == roll
    assert analyser.calls == []


@run_async
async def test_a_decision_that_already_carries_a_comment_keeps_it() -> None:
    analyser = RecordingAnalyser()
    said = replace(PLAY, comment=Comment(kind="comment", text="Hit loose."))
    seat = AnalysingSeat(Scripted(said), analyser=analyser, name=NAME)

    decision = await seat.decide(OPENING)

    assert decision == said
    assert analyser.calls == []


@run_async
async def test_a_play_that_ends_the_game_leaves_no_position_to_value() -> None:
    analyser = RecordingAnalyser()
    request = request_for(single_play())
    winning = Decision(action=Action.PLAY, play_id=PlayId(0))
    seat = AnalysingSeat(Scripted(winning), analyser=analyser, name=NAME)

    decision = await seat.decide(request)

    assert decision == winning
    assert analyser.calls == []


@run_async
async def test_a_network_that_cannot_answer_leaves_the_decision_as_it_was() -> None:
    seat = AnalysingSeat(
        Scripted(PLAY), analyser=RecordingAnalyser(answers=False), name=NAME
    )

    assert await seat.decide(OPENING) == PLAY


@run_async
async def test_a_network_that_raises_never_costs_the_seat_its_decision(
    caplog: pytest.LogCaptureFixture,
) -> None:
    seat = AnalysingSeat(Scripted(PLAY), analyser=Raising(), name=NAME)

    with caplog.at_level(logging.ERROR):
        decision = await seat.decide(OPENING)

    assert decision == PLAY
    assert "TD 2-ply: the position after its play cannot be analysed" in caplog.text
    assert "the network fell over" in caplog.text


@run_async
async def test_a_play_the_request_does_not_have_leaves_the_decision_as_it_was(
    caplog: pytest.LogCaptureFixture,
) -> None:
    wrong = Decision(action=Action.PLAY, play_id=PlayId(99))
    seat = AnalysingSeat(Scripted(wrong), analyser=RecordingAnalyser(), name=NAME)

    with caplog.at_level(logging.ERROR):
        decision = await seat.decide(OPENING)

    assert decision == wrong
    assert "cannot be analysed" in caplog.text


@run_async
async def test_a_failing_agent_is_not_hidden_by_the_seat() -> None:
    class Failing(Agent):
        @override
        async def decide(self, request: DecisionRequest) -> Decision:
            msg = "the agent failed"
            raise RuntimeError(msg)

    seat = AnalysingSeat(Failing(), analyser=RecordingAnalyser(), name=NAME)

    with pytest.raises(RuntimeError, match="the agent failed"):
        await seat.decide(OPENING)


def test_only_the_network_bots_are_marked_as_saying_their_numbers() -> None:
    marked = {entry.id for entry in ladder_entries() if entry.commentary == "analysis"}

    assert marked == {"bot-td-0ply", "bot-td-1ply", "bot-td-2ply"}


def test_with_analysis_wraps_the_seat_of_every_marked_entry_and_no_other() -> None:
    entries = ladder_entries()
    analyser = RecordingAnalyser()

    wrapped = with_analysis(entries, analyser)

    assert [entry.id for entry in wrapped] == [entry.id for entry in entries]
    for before, after in zip(entries, wrapped, strict=True):
        if before.commentary == "analysis":
            assert after.seat is not before.seat
            assert after.display_name == before.display_name
        else:
            assert after is before


def test_a_wrapped_seat_is_an_analysing_seat_named_as_the_bot() -> None:
    (entry,) = (e for e in ladder_entries() if e.id == "bot-td-1ply")
    (wrapped,) = with_analysis((entry,), RecordingAnalyser())

    with PolicyPool(workers=1) as pool:
        seat = wrapped.seat(pool, BotTuning(), SeatOptions())

    assert isinstance(seat, AnalysingSeat)
