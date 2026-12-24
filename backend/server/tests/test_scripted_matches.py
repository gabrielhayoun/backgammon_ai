"""Complete matches played through the use cases, with seeded dice (spec BG-21, I002).

A guest plays a 3-point match against the Random bot's user. The test plays both seats
through ``HandleTurnCommand``: the guest's turns with the guest's principal, the bot's
with the bot's own principal, as the match session will (BG-22). The first game is
doubled and taken; otherwise every play is the first legal one. After every command
the outcome must be the fold of the events it recorded, the snapshot must agree, and
every committed event must have been published once, in order, after its commit.
"""

from dataclasses import dataclass, field

from server_builders import (
    DECIDER,
    ONE_POINT,
    RANDOM,
    THREE_POINTS,
    principal,
    run_async,
)
from server_harness import Harness

from backgammon_engine import (
    CubeOffered,
    CubeTaken,
    DiceRolled,
    GameWon,
    MatchState,
    MatchWon,
    OpeningRolled,
    Phase,
    PlayId,
    Side,
)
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
from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import CmdId, MatchId, TurnId
from backgammon_server.application.matches import RecordedEvent
from backgammon_server.application.start_match import AgainstBot, HotSeat, NewMatch
from backgammon_server.infrastructure.dice import SeededDiceSource

MOST_COMMANDS = 2_000
"""A bound no complete match of these tests comes near: a match that needs more is a
bug, not a long game."""


@dataclass(slots=True)
class Script:
    """Plays a match to its end: who acts for each side, and what it does.

    :param players: The principal that acts for each side.
    :param double_first: Whether the first turn of the match is doubled and taken.
    """

    players: dict[Side, Principal]
    double_first: bool = False
    commands: int = 0
    doubled: bool = field(default=False, init=False)

    def next_action(self, state: MatchState) -> TurnAction:
        """Return what the acting seat does: the first legal play, rarely a double."""
        match state.phase:
            case Phase.GAME_OVER:
                return StartNextGame()
            case Phase.TURN_START if self.double_first and not self.doubled:
                self.doubled = True
                return Double()
            case Phase.TURN_START:
                return RollDice()
            case Phase.AWAITING_PLAY:
                return ChoosePlay(play_id=PlayId(0))
            case Phase.CUBE_OFFERED:
                return AnswerDouble(take=True)
            case _:
                msg = f"the script never reaches {state.phase.name} but at the end"
                raise AssertionError(msg)

    def principal_for(self, state: MatchState, action: TurnAction) -> Principal:
        """Return who sends ``action``: the acting side's player, else White's."""
        side = acting_side(state, action)
        return self.players[Side.WHITE if side is None else side]


async def play_out(harness: Harness, match: MatchId, script: Script) -> MatchState:
    """Play ``match`` to its end, checking every command on the way."""
    state, version = await harness.current(match)
    while state.phase is not Phase.MATCH_OVER:
        assert script.commands < MOST_COMMANDS, "the match did not end"
        action = script.next_action(state)
        who = script.principal_for(state, action)
        script.commands += 1
        outcome = await harness.handle_turn_command.execute(
            who,
            TurnCommand(
                match_id=match,
                cmd_id=CmdId(f"cmd-{script.commands}"),
                turn_id=TurnId(version),
                action=action,
            ),
        )
        recorded = [event.event for event in outcome.events]
        assert [event.seq for event in outcome.events] == list(
            range(version + 1, outcome.version + 1)
        )
        assert DECIDER.fold(recorded, state) == outcome.state
        snapshot = await harness.get_match_snapshot.execute(who, match)
        assert (snapshot.state, snapshot.version) == (outcome.state, outcome.version)
        state, version = outcome.state, outcome.version
    return state


def dice_in(log: tuple[RecordedEvent, ...]) -> list[tuple[int, int]]:
    """Every roll the log records, in order: opening rolls and turn rolls."""
    return [
        (recorded.event.dice.first, recorded.event.dice.second)
        for recorded in log
        if isinstance(recorded.event, OpeningRolled | DiceRolled)
    ]


async def a_match_against_the_bot(seed: int) -> tuple[Harness, MatchId, MatchState]:
    """A guest plays the Random bot to 3 points, doubling the first turn."""
    harness = Harness(dice=SeededDiceSource(seed))
    guest = await harness.create_guest.execute()
    started = await harness.start_match.execute(
        guest.principal,
        NewMatch(settings=THREE_POINTS, opponent=AgainstBot(bot_id=RANDOM.id)),
    )
    script = Script(
        players={Side.WHITE: guest.principal, Side.BLACK: principal(RANDOM)},
        double_first=True,
    )
    final = await play_out(harness, started.match_id, script)
    return harness, started.match_id, final


@run_async
async def test_a_guest_plays_a_three_point_match_against_the_bot_to_its_end() -> None:
    harness, match, final = await a_match_against_the_bot(seed=2026)
    log = await harness.log(match)

    assert final.phase is Phase.MATCH_OVER
    assert final.winner is not None
    assert final.score.of(final.winner) >= 3
    assert DECIDER.fold(recorded.event for recorded in log) == final
    games = [recorded.event for recorded in log if isinstance(recorded.event, GameWon)]
    for side in Side:
        points = sum(game.points for game in games if game.winner is side)
        assert final.score.of(side) == points
    assert log[-1].event == MatchWon(winner=final.winner)


@run_async
async def test_the_first_game_is_doubled_and_taken_before_anyone_wins() -> None:
    harness, match, _ = await a_match_against_the_bot(seed=2026)
    kinds = [type(recorded.event) for recorded in await harness.log(match)]

    assert kinds.index(CubeOffered) < kinds.index(CubeTaken) < kinds.index(GameWon)
    assert kinds.count(CubeOffered) == 1


@run_async
async def test_every_die_drawn_is_committed_and_published_in_order() -> None:
    harness, match, _ = await a_match_against_the_bot(seed=2026)
    log = await harness.log(match)
    replay = SeededDiceSource(2026)

    expected = [replay.roll() for _ in dice_in(log)]

    assert dice_in(log) == [(dice.first, dice.second) for dice in expected]
    assert harness.publisher.events_of(match) == list(log)
    assert all(harness.publisher.committed_when_published)


@run_async
async def test_the_same_seed_plays_the_same_match() -> None:
    first, first_match, _ = await a_match_against_the_bot(seed=7)
    second, second_match, _ = await a_match_against_the_bot(seed=7)

    assert await first.log(first_match) == await second.log(second_match)


@run_async
async def test_a_guest_plays_a_hot_seat_match_alone_to_its_end() -> None:
    harness = Harness(dice=SeededDiceSource(11))
    guest = await harness.create_guest.execute()
    started = await harness.start_match.execute(
        guest.principal, NewMatch(settings=ONE_POINT, opponent=HotSeat())
    )
    script = Script(players=dict.fromkeys(Side, guest.principal))

    final = await play_out(harness, started.match_id, script)

    assert final.phase is Phase.MATCH_OVER
    assert final.winner is not None
    assert final.score.of(final.winner) >= 1
