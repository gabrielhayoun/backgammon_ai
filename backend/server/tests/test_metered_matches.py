"""Matches against metered bots: the difficulty and the one-match limit (spec BG-65).

U004: a guest's start stores the chosen difficulty, or the bot's default, for a bot with
levels, and none for the others; a guest and an outside bot each have one match against
a metered bot in progress at most. U003: the match sessions build each seat with its
match and its difficulty.
"""

import random
from datetime import timedelta

import pytest
from server_bot_api import SPARRING, add_users, bot_match
from server_builders import (
    ALICE,
    BLACK,
    FIVE_POINTS,
    RANDOM,
    a_user,
    principal,
    run_async,
)
from server_fakes import FakeCatalogue
from server_harness import Harness
from server_sessions import InstantAgent, SessionRig

from backgammon_ai.agent import Agent
from backgammon_ai.policies import RandomPolicy
from backgammon_engine import Side
from backgammon_server.application import (
    ACTIVE_WITHIN,
    AgainstBot,
    BotSeating,
    HotSeat,
    MatchId,
    MatchSessions,
    NewMatch,
    SeatOptions,
    StartBotMatch,
    StartMatch,
    TooManyMatchesError,
    UserId,
    UserKind,
    check_metered_limit,
    seat_difficulty,
)
from backgammon_server.application.seats import AgentSeat, ClientSeat

CLAUDE = a_user("bot-claude-opus-5-5", kind=UserKind.BOT)
HAIKU = a_user("bot-claude-haiku-5-5", kind=UserKind.BOT)


def metered_catalogue() -> FakeCatalogue:
    return FakeCatalogue(RANDOM.id, CLAUDE.id, HAIKU.id, metered=(CLAUDE.id, HAIKU.id))


async def a_harness() -> Harness:
    harness = Harness(catalogue=metered_catalogue())
    async with harness.database.unit_of_work() as uow:
        await uow.users.add(CLAUDE)
        await uow.users.add(HAIKU)
        await uow.commit()
    return harness


async def stored_seats(harness: Harness, match_id: MatchId) -> tuple[object, object]:
    async with harness.database.unit_of_work() as uow:
        record = await uow.matches.get(match_id)
    assert record is not None
    return record.seats.white_difficulty, record.seats.black_difficulty


@pytest.mark.parametrize(
    ("opponent", "expected"),
    [
        (AgainstBot(bot_id=CLAUDE.id, difficulty="hard"), (None, "hard")),
        (AgainstBot(bot_id=CLAUDE.id), (None, "medium")),
        (AgainstBot(bot_id=CLAUDE.id, side=BLACK, difficulty="easy"), ("easy", None)),
        (AgainstBot(bot_id=RANDOM.id, difficulty="hard"), (None, None)),
        (HotSeat(), (None, None)),
    ],
    ids=["chosen", "default", "bot-plays-white", "no-levels", "hot-seat"],
)
@run_async
async def test_a_bot_with_levels_keeps_the_difficulty_the_start_chose(
    opponent: AgainstBot | HotSeat, expected: tuple[object, object]
) -> None:
    harness = await a_harness()

    snapshot = await harness.start_match.execute(
        principal(ALICE), NewMatch(settings=FIVE_POINTS, opponent=opponent)
    )

    assert await stored_seats(harness, snapshot.match_id) == expected


@run_async
async def test_a_difficulty_the_bot_does_not_offer_is_its_default() -> None:
    bot = await metered_catalogue().find(CLAUDE.id)
    assert bot is not None
    narrow = bot.__class__(
        id=bot.id,
        display_name=bot.display_name,
        summary=bot.summary,
        rung=bot.rung,
        available=True,
        difficulties=("easy", "medium"),
        default_difficulty="medium",
        metered=True,
    )

    assert seat_difficulty(narrow, "hard") == "medium"
    assert seat_difficulty(narrow, "easy") == "easy"


@run_async
async def test_a_guest_has_one_match_against_a_metered_bot_in_progress() -> None:
    harness = await a_harness()
    alice = principal(ALICE)
    await harness.start_match.execute(
        alice, NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=CLAUDE.id))
    )

    with pytest.raises(TooManyMatchesError, match="against Bot bot-claude-opus-5-5"):
        await harness.start_match.execute(
            alice,
            NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=HAIKU.id)),
        )
    await harness.start_match.execute(
        alice, NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=RANDOM.id))
    )


@run_async
async def test_an_opponent_the_catalogue_no_longer_knows_is_not_counted() -> None:
    catalogue = metered_catalogue()

    await check_metered_limit(
        catalogue, principal(ALICE), [UserId("bot-gone"), RANDOM.id]
    )
    with pytest.raises(TooManyMatchesError):
        await check_metered_limit(
            catalogue, principal(ALICE), [UserId("bot-gone"), CLAUDE.id]
        )


@run_async
async def test_a_metered_match_untouched_for_an_hour_no_longer_counts() -> None:
    harness = await a_harness()
    alice = principal(ALICE)
    await harness.start_match.execute(
        alice,
        NewMatch(
            settings=FIVE_POINTS, opponent=AgainstBot(bot_id=CLAUDE.id, side=BLACK)
        ),
    )
    harness.clock.advance(ACTIVE_WITHIN + timedelta(seconds=1))

    snapshot = await harness.start_match.execute(
        alice, NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=HAIKU.id))
    )

    assert snapshot.black.user_id == HAIKU.id


def a_rig() -> SessionRig:
    bot = InstantAgent(RandomPolicy(random.Random(1)))  # noqa: S311 - game play
    return SessionRig(agents={RANDOM.id: bot, CLAUDE.id: bot, HAIKU.id: bot})


def bot_starts(rig: SessionRig) -> StartBotMatch:
    harness = rig.harness
    return StartBotMatch(
        unit_of_work=harness.unit_of_work,
        publisher=harness.publisher,
        clock=harness.clock,
        ids=harness.ids,
        sessions=rig.sessions,
        catalogue=metered_catalogue(),
    )


@pytest.mark.parametrize("side", [Side.WHITE, Side.BLACK])
@run_async
async def test_an_outside_bot_has_one_match_against_a_metered_bot_too(
    side: Side,
) -> None:
    rig = a_rig()
    await add_users(rig.harness, SPARRING, CLAUDE, HAIKU)
    starts = bot_starts(rig)
    sparring = principal(SPARRING)
    first = await starts.execute(
        sparring,
        NewMatch(
            settings=FIVE_POINTS, opponent=AgainstBot(bot_id=CLAUDE.id, side=side)
        ),
    )

    with pytest.raises(TooManyMatchesError, match="paid calls"):
        await starts.execute(
            sparring,
            NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=HAIKU.id)),
        )
    other = await starts.execute(sparring, bot_match())

    claude_side = side.opponent
    seats = await stored_seats(rig.harness, first.match_id)
    assert seats == (
        ("medium", None) if claude_side is Side.WHITE else (None, "medium")
    )
    assert await stored_seats(rig.harness, other.match_id) == (None, None)
    await rig.sessions.close()


def starts_for_guests(harness: Harness) -> StartMatch:
    return StartMatch(
        unit_of_work=harness.unit_of_work,
        publisher=harness.publisher,
        clock=harness.clock,
        ids=harness.ids,
        catalogue=metered_catalogue(),
    )


class RecordingSeating:
    """A seating that records the options of every seat it builds."""

    def __init__(self, agent: Agent, *, none_for: UserId | None = None) -> None:
        self.agent_of = agent
        self.none_for = none_for
        self.built: list[tuple[UserId, SeatOptions]] = []

    def bot_ids(self) -> tuple[UserId, ...]:
        return (RANDOM.id, CLAUDE.id)

    def agent(self, bot_id: UserId, options: SeatOptions) -> Agent | None:
        self.built.append((bot_id, options))
        return None if bot_id == self.none_for else self.agent_of


SEATING: BotSeating = RecordingSeating(
    InstantAgent(RandomPolicy(random.Random(0)))  # noqa: S311 - game play
)
"""A recording seating is a seating, as mypy checks."""


@run_async
async def test_the_sessions_build_each_bot_seat_with_its_match_and_difficulty() -> None:
    rig = SessionRig()
    harness = rig.harness
    await add_users(harness, CLAUDE)
    seating = RecordingSeating(InstantAgent(RandomPolicy(random.Random(2))))  # noqa: S311
    sessions = MatchSessions(ports=rig.ports, agents=seating)
    started = await starts_for_guests(harness).execute(
        principal(ALICE),
        NewMatch(
            settings=FIVE_POINTS,
            opponent=AgainstBot(bot_id=CLAUDE.id, difficulty="easy"),
        ),
    )

    session = await sessions.session(started.match_id)

    assert seating.built == [
        (CLAUDE.id, SeatOptions(difficulty="easy", match_id=started.match_id))
    ]
    assert isinstance(session.seats.black, AgentSeat)
    assert isinstance(session.seats.white, ClientSeat)
    await sessions.close()
    await rig.sessions.close()


@run_async
async def test_a_bot_whose_seating_builds_no_agent_holds_a_client_seat() -> None:
    rig = SessionRig()
    harness = rig.harness
    await add_users(harness, CLAUDE)
    seating = RecordingSeating(
        InstantAgent(RandomPolicy(random.Random(2))),  # noqa: S311
        none_for=CLAUDE.id,
    )
    sessions = MatchSessions(ports=rig.ports, agents=seating)
    started = await starts_for_guests(harness).execute(
        principal(ALICE),
        NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=CLAUDE.id)),
    )

    session = await sessions.session(started.match_id)

    assert session.seats.black == ClientSeat(user_id=CLAUDE.id)
    await sessions.close()
    await rig.sessions.close()
