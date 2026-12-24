"""A restart mid-match over PostgreSQL: nothing lost, nothing re-rolled (spec BG-36).

The M3 gate "a restart mid-match resumes" (US-09, SM-08, UAT-15), at the level of the
wired application: ``build_application``, ``start_application`` and
``shutdown_application``, as the app's lifespan runs them. Each test plays part of a
match between a guest and the Random bot over a fresh database, with seeded dice, and
stops the server: once while the guest must play the dice she rolled (I003), once while
the bot must play its own (I004). A second server over the same database then shows the
same position, dice and log, and plays on: its sweeper resumes the bot, and it draws
new dice only for new rolls.

The bots think in their process pool, so the tests wait on the sessions' state
(``eventually``), never on delays. The first server of I004 holds the bot's play with a
gated agent, so that it stops while the bot must act.
"""

import uuid
from collections.abc import Callable
from typing import Final

from server_builders import FIVE_POINTS, run_async
from server_sessions import GatedAgent, ScriptedPerson, assert_no_tasks_left, eventually

from backgammon_ai.decisions import Action, Decision, DecisionKind
from backgammon_engine import (
    Dice,
    DiceRolled,
    MatchState,
    OpeningRolled,
    Phase,
    PlayMade,
    Side,
)
from backgammon_server.application import (
    AgainstBot,
    CmdId,
    MatchId,
    MatchSession,
    NewMatch,
    PendingDecision,
    Principal,
    RecordedEvent,
    RollDice,
    TurnAction,
    TurnCommand,
    load_match,
)
from backgammon_server.application.ports import DiceSource
from backgammon_server.infrastructure.dice import SeededDiceSource
from backgammon_server.infrastructure.postgres import PostgresDatabase
from backgammon_server.main import (
    RANDOM_BOT_ID,
    Application,
    build_application,
    shutdown_application,
    start_application,
)

BLACK_OPENS: Final = 36
"""Dice of a first server where the bot, Black, wins the opening roll (2-6), plays it,
and the guest then rolls 6-6."""

WHITE_OPENS: Final = 37
"""Dice of a first server where the guest, White, wins the opening roll (5-1), and the
bot then rolls 4-6."""

AFTER_RESTART: Final = 99
"""Dice of the second server."""

MOST: Final = 200
"""How many decisions a test answers before it gives up on reaching its stop."""


class RecordingDice:
    """Dice drawn from another source, each roll written down.

    :param inner: Where the dice come from.
    """

    def __init__(self, inner: DiceSource) -> None:
        self._inner = inner
        self.drawn: list[Dice] = []

    def roll(self) -> Dice:
        """Roll the inner source's dice, and write them down."""
        dice = self._inner.roll()
        self.drawn.append(dice)
        return dice


# --------------------------------------------------------------------- helpers


def owed(session: MatchSession, who: Principal) -> list[PendingDecision]:
    """Return the decisions ``who`` owes the match now."""
    return [d for d in session.pending if d.user_id == who.user_id]


def settled(session: MatchSession, who: Principal) -> Callable[[], bool]:
    """Return whether the match waits on ``who``, or is over: no bot is acting."""
    return lambda: bool(owed(session, who)) or session.state.phase is Phase.MATCH_OVER


def command(decision: PendingDecision, action: TurnAction) -> TurnCommand:
    """Return the command that answers ``decision``, with a new command id."""
    return TurnCommand(
        match_id=decision.match_id,
        cmd_id=CmdId(str(uuid.uuid4())),
        turn_id=decision.turn_id,
        action=action,
    )


def rolls(events: tuple[RecordedEvent, ...]) -> list[Dice]:
    """Return the dice the events rolled, in order: openings, ties included."""
    return [
        recorded.event.dice
        for recorded in events
        if isinstance(recorded.event, OpeningRolled | DiceRolled)
    ]


async def log_of(app: Application, match_id: MatchId) -> tuple[RecordedEvent, ...]:
    """Read the match's whole log from the server's database."""
    async with app.database.unit_of_work() as uow:
        return await uow.matches.events(match_id)


async def stored(app: Application, match_id: MatchId) -> tuple[MatchState, int]:
    """Read the match as the server's database holds it: its state and version."""
    async with app.database.unit_of_work() as uow:
        loaded = await load_match(uow.matches, match_id)
    return loaded.state, loaded.version


async def a_match_against_random(app: Application) -> tuple[Principal, MatchSession]:
    """Start a guest's match against the Random bot, and build its session."""
    guest = await app.create_guest.execute()
    started = await app.start_match.execute(
        guest.principal,
        NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=RANDOM_BOT_ID)),
    )
    session = await app.match_sessions.session(started.match_id)
    return guest.principal, session


async def play_until(
    app: Application,
    session: MatchSession,
    who: Principal,
    stop: Callable[[PendingDecision], bool],
) -> PendingDecision:
    """Answer ``who``'s decisions as a scripted person, until one meets ``stop``."""
    person = ScriptedPerson()
    for _ in range(MOST):
        await eventually(lambda: bool(owed(session, who)))
        decision = owed(session, who)[0]
        if stop(decision):
            return decision
        await app.match_sessions.submit(who, command(decision, person.answer(decision)))
    msg = "the guest never got the decision the test stops at"
    raise AssertionError(msg)


async def play_until_the_bot_must_play(
    app: Application, session: MatchSession, who: Principal, bot: GatedAgent
) -> None:
    """Answer the guest's decisions, and let the bot roll, until the bot must play."""
    person = ScriptedPerson()
    for _ in range(MOST):
        await eventually(lambda: bot.waiting is not None or bool(owed(session, who)))
        request = bot.waiting
        if request is not None and request.kind is DecisionKind.PLAY:
            return
        if request is not None:
            bot.answer(Decision(action=Action.ROLL))
            continue
        decision = owed(session, who)[0]
        await app.match_sessions.submit(who, command(decision, person.answer(decision)))
    msg = "the bot never had to play"
    raise AssertionError(msg)


def assert_kept_and_continued(
    before: tuple[RecordedEvent, ...], after: tuple[RecordedEvent, ...]
) -> tuple[RecordedEvent, ...]:
    """Check that ``after`` holds ``before`` unchanged, then numbered events; return
    the events recorded after the restart."""
    assert after[: len(before)] == before
    assert [recorded.seq for recorded in after] == list(range(1, len(after) + 1))
    return after[len(before) :]


# --------------------------------------------------------------------- the restarts


@run_async
async def test_a_restart_while_the_guest_must_play_keeps_her_dice(
    database_url: str,
) -> None:
    first = build_application(
        database=PostgresDatabase(database_url), dice=SeededDiceSource(BLACK_OPENS)
    )
    await start_application(first)
    try:
        alice, session = await a_match_against_random(first)
        rolled = await play_until(
            first, session, alice, lambda d: d.state.phase is Phase.AWAITING_PLAY
        )
        before = await log_of(first, session.match_id)
    finally:
        await shutdown_application(first)
    assert before[-1].event == DiceRolled(side=Side.WHITE, dice=Dice(6, 6))

    dice = RecordingDice(SeededDiceSource(AFTER_RESTART))
    second = build_application(database=PostgresDatabase(database_url), dice=dice)
    try:
        assert await stored(second, rolled.match_id) == (rolled.state, rolled.turn_id)
        await start_application(second)
        assert second.match_sessions.active == frozenset()  # she must act: no bot
        assert await second.match_sessions.pending_decisions(
            alice, rolled.match_id
        ) == (rolled,)
        play = ScriptedPerson().answer(rolled)  # the first legal play of her dice
        await second.match_sessions.submit(alice, command(rolled, play))
        session = await second.match_sessions.session(rolled.match_id)
        await eventually(settled(session, alice))
        after = await log_of(second, rolled.match_id)
    finally:
        await shutdown_application(second)

    new = assert_kept_and_continued(before, after)
    assert isinstance(new[0].event, PlayMade)
    assert new[0].event.side is Side.WHITE  # her play, with the dice she had rolled
    assert dice.drawn == rolls(new)  # dice only for the rolls after hers
    assert_no_tasks_left()


@run_async
async def test_a_restart_while_the_bot_must_play_resumes_it_with_its_dice(
    database_url: str,
) -> None:
    gated = GatedAgent()
    first = build_application(
        database=PostgresDatabase(database_url),
        dice=SeededDiceSource(WHITE_OPENS),
        agents={RANDOM_BOT_ID: gated},
    )
    await start_application(first)
    try:
        alice, session = await a_match_against_random(first)
        await play_until_the_bot_must_play(first, session, alice, gated)
        bot_turn = (session.state, session.version)
        before = await log_of(first, session.match_id)
    finally:
        await shutdown_application(first)
    match = session.match_id
    assert before[-1].event == DiceRolled(side=Side.BLACK, dice=Dice(4, 6))

    dice = RecordingDice(SeededDiceSource(AFTER_RESTART))
    second = build_application(database=PostgresDatabase(database_url), dice=dice)
    try:
        assert await stored(second, match) == bot_turn  # its dice are kept
        await start_application(second)
        assert second.match_sessions.active == {match}  # built by the sweep, by nobody
        session = await second.match_sessions.session(match)
        await eventually(settled(session, alice))  # the real bot played, in its pool
        played = assert_kept_and_continued(before, await log_of(second, match))
        assert dice.drawn == rolls(played) == []  # its play drew no dice
        (turn_start,) = owed(session, alice)
        await second.match_sessions.submit(alice, command(turn_start, RollDice()))
        await eventually(
            lambda: (
                any(d.turn_id > turn_start.turn_id for d in owed(session, alice))
                or session.state.phase is Phase.MATCH_OVER
            )
        )
        after = await log_of(second, match)
    finally:
        await shutdown_application(second)

    new = assert_kept_and_continued(before, after)
    assert isinstance(new[0].event, PlayMade)
    assert new[0].event.side is Side.BLACK  # the bot played the dice it had rolled
    assert len(dice.drawn) >= 1
    assert dice.drawn == rolls(new)  # her roll, and any roll after it: new rolls only
    assert_no_tasks_left()
