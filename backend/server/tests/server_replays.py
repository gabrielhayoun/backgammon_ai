"""Played matches for the history and replay tests (spec BG-44).

The tests import this module as ``server_replays``. :func:`play_match` plays a match
through ``HandleTurnCommand`` the way ``test_scripted_matches`` does: the first legal
play every turn, a double that is taken at the first turn if asked, and each seat's
action sent with that seat's own principal. It works over any store, so the gate test
runs it on both.
"""

from collections.abc import Mapping
from typing import Final

from backgammon_engine import MatchState, Phase, PlayId, Side
from backgammon_server.application.actions import (
    AnswerDouble,
    ChoosePlay,
    Double,
    RollDice,
    StartNextGame,
    TurnAction,
    TurnCommand,
    acting_side,
)
from backgammon_server.application.handle_turn_command import HandleTurnCommand
from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import CmdId, MatchId, TurnId
from backgammon_server.application.loading import load_match
from backgammon_server.application.ports import UnitOfWorkFactory

MOST_COMMANDS: Final = 2_000
"""A bound no complete match of these tests comes near."""


def next_action(state: MatchState, *, double: bool) -> TurnAction:
    """Return what the seat that must act does: its first legal play, or a double."""
    match state.phase:
        case Phase.GAME_OVER:
            return StartNextGame()
        case Phase.TURN_START if double:
            return Double()
        case Phase.TURN_START:
            return RollDice()
        case Phase.AWAITING_PLAY:
            return ChoosePlay(play_id=PlayId(0))
        case Phase.CUBE_OFFERED:
            return AnswerDouble(take=True)
        case _:
            msg = f"a played match never waits in {state.phase.name}"
            raise AssertionError(msg)


async def play_match(
    handle: HandleTurnCommand,
    unit_of_work: UnitOfWorkFactory,
    match: MatchId,
    players: Mapping[Side, Principal],
    *,
    double_first: bool = False,
) -> MatchState:
    """Play a match from where it stands until it is over.

    :param handle: The use case every seat's action goes through.
    :param unit_of_work: Opens the store the match lives in, to read where it stands.
    :param match: The match, which exists.
    :param players: The principal that acts for each side.
    :param double_first: Whether the first turn is doubled and taken.
    :return: The match's final state.
    """
    async with unit_of_work() as uow:
        loaded = await load_match(uow.matches, match)
    state, version = loaded.state, loaded.version
    doubled = not double_first
    sent = 0
    while state.phase is not Phase.MATCH_OVER:
        assert sent < MOST_COMMANDS, "the match did not end"
        double = not doubled and state.phase is Phase.TURN_START
        action = next_action(state, double=double)
        doubled = doubled or double
        side = acting_side(state, action)
        sent += 1
        outcome = await handle.execute(
            players[Side.WHITE if side is None else side],
            TurnCommand(
                match_id=match,
                cmd_id=CmdId(f"play-{sent}"),
                turn_id=TurnId(version),
                action=action,
            ),
        )
        state, version = outcome.state, outcome.version
    return state
