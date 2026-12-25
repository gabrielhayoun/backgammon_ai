"""Starting a match against a bot or in hot-seat: the first command of every match."""

import asyncio
from dataclasses import replace
from datetime import timedelta

import pytest
from server_builders import (
    ALICE,
    BLACK,
    BOB,
    FIVE_POINTS,
    MONEY_JACOBY,
    NOW,
    RANDOM,
    SPECTATOR,
    WHITE,
    a_user,
    match_over,
    principal,
    run_async,
)
from server_fakes import FakeCatalogue
from server_harness import Harness

from backgammon_engine import (
    MatchCreated,
    MatchSettings,
    MatchState,
    Phase,
    SeatId,
    Side,
)
from backgammon_server.application.errors import (
    BotNotFoundError,
    BotUnavailableError,
    RoleRequiredError,
    TooManyMatchesError,
)
from backgammon_server.application.identity import User, UserKind
from backgammon_server.application.ids import MatchId, TurnId, UserId
from backgammon_server.application.matches import (
    MatchRecord,
    MatchSnapshot,
    Player,
    RecordedEvent,
    Seats,
)
from backgammon_server.application.start_match import (
    ACTIVE_WITHIN,
    AgainstBot,
    HotSeat,
    NewMatch,
    Opponent,
    StartMatch,
)

MATCH = MatchId("match-1")
TD = UserId("bot-td-1ply")


def creation(white: User, black: User, settings: MatchSettings) -> RecordedEvent:
    return RecordedEvent(
        seq=1,
        event=MatchCreated(
            settings=settings, white=SeatId(white.id), black=SeatId(black.id)
        ),
        cmd_id=None,
        recorded_at=NOW,
    )


@pytest.mark.parametrize(
    ("opponent", "white", "black"),
    [
        (HotSeat(), ALICE, ALICE),
        (AgainstBot(bot_id=RANDOM.id), ALICE, RANDOM),
        (AgainstBot(bot_id=RANDOM.id, side=WHITE), ALICE, RANDOM),
        (AgainstBot(bot_id=RANDOM.id, side=BLACK), RANDOM, ALICE),
    ],
    ids=["hot-seat", "bot, default side", "bot, White", "bot, Black"],
)
@run_async
async def test_a_match_is_created_with_its_seats_its_row_and_its_creation(
    opponent: Opponent, white: User, black: User
) -> None:
    harness = Harness()

    snapshot = await harness.start_match.execute(
        principal(ALICE), NewMatch(settings=FIVE_POINTS, opponent=opponent)
    )

    state = MatchState(settings=FIVE_POINTS, phase=Phase.GAME_OVER)
    assert snapshot == MatchSnapshot(
        match_id=MATCH,
        white=Player.of(white),
        black=Player.of(black),
        state=state,
        version=1,
    )
    assert snapshot.turn_id == TurnId(1)
    assert await harness.record(MATCH) == MatchRecord(
        match_id=MATCH,
        seats=Seats(white=white.id, black=black.id),
        state=state,
        version=1,
        created_at=NOW,
        updated_at=NOW,
    )
    assert await harness.log(MATCH) == (creation(white, black, FIVE_POINTS),)


@run_async
async def test_the_creation_is_published_once_after_its_commit() -> None:
    harness = Harness()

    await harness.start_match.execute(
        principal(ALICE), NewMatch(settings=FIVE_POINTS, opponent=HotSeat())
    )

    assert harness.publisher.published == [
        (MATCH, (creation(ALICE, ALICE, FIVE_POINTS),))
    ]
    assert harness.publisher.committed_when_published == [True]


@pytest.mark.parametrize("settings", [FIVE_POINTS, MONEY_JACOBY], ids=repr)
@run_async
async def test_the_match_is_played_with_the_requested_settings(
    settings: MatchSettings,
) -> None:
    harness = Harness()

    snapshot = await harness.start_match.execute(
        principal(BOB), NewMatch(settings=settings, opponent=HotSeat())
    )

    assert snapshot.state.settings == settings


@run_async
async def test_every_match_gets_a_new_id() -> None:
    harness = Harness()
    request = NewMatch(settings=FIVE_POINTS, opponent=HotSeat())

    first = await harness.start_match.execute(principal(ALICE), request)
    second = await harness.start_match.execute(principal(ALICE), request)

    assert (first.match_id, second.match_id) == ("match-1", "match-2")


@pytest.mark.parametrize(
    ("user", "error"),
    [(RANDOM, "is a bot"), (SPECTATOR, "needs the player role")],
    ids=["a bot", "no player role"],
)
@run_async
async def test_only_people_who_may_play_start_matches(user: User, error: str) -> None:
    harness = Harness()

    with pytest.raises(RoleRequiredError, match=error):
        await harness.start_match.execute(
            principal(user), NewMatch(settings=FIVE_POINTS, opponent=HotSeat())
        )

    assert await harness.record(MATCH) is None
    assert harness.publisher.published == []


@pytest.mark.parametrize(
    "bot_id", [UserId("bot-missing"), BOB.id], ids=["no such user", "not a bot"]
)
@run_async
async def test_a_match_against_a_bot_needs_a_bot(bot_id: UserId) -> None:
    harness = Harness()

    with pytest.raises(BotNotFoundError, match=f"no built-in bot has id {bot_id}"):
        await harness.start_match.execute(
            principal(ALICE),
            NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=bot_id)),
        )

    assert await harness.record(MATCH) is None
    assert harness.publisher.published == []


def test_a_principal_plays_white_against_a_bot_unless_it_asks_for_black() -> None:
    assert AgainstBot(bot_id=RANDOM.id).side is Side.WHITE


# --------------------------------------------------------------------- the catalogue


@run_async
async def test_a_bot_that_cannot_play_is_refused_and_nothing_is_stored() -> None:
    harness = Harness()
    start = StartMatch(
        unit_of_work=harness.unit_of_work,
        publisher=harness.publisher,
        clock=harness.clock,
        ids=harness.ids,
        catalogue=FakeCatalogue(RANDOM.id, TD, unavailable={TD}),
    )

    with pytest.raises(BotUnavailableError, match="is not available"):
        await start.execute(
            principal(ALICE),
            NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=TD)),
        )

    assert await harness.record(MATCH) is None
    assert harness.publisher.published == []


@run_async
async def test_a_catalogue_bot_whose_user_is_not_stored_is_no_bot_to_play() -> None:
    harness = Harness()
    start = StartMatch(
        unit_of_work=harness.unit_of_work,
        publisher=harness.publisher,
        clock=harness.clock,
        ids=harness.ids,
        catalogue=FakeCatalogue(TD),
    )

    with pytest.raises(BotNotFoundError, match=f"no bot has id {TD}"):
        await start.execute(
            principal(ALICE),
            NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=TD)),
        )

    assert await harness.record(MATCH) is None


@run_async
async def test_a_registered_outside_bot_is_no_opponent_for_a_person() -> None:
    harness = Harness()
    async with harness.database.unit_of_work() as uow:
        await uow.users.add(a_user("outside", kind=UserKind.BOT, owner_id="bob"))
        await uow.commit()

    with pytest.raises(BotNotFoundError, match="no built-in bot has id outside"):
        await harness.start_match.execute(
            principal(ALICE),
            NewMatch(
                settings=FIVE_POINTS, opponent=AgainstBot(bot_id=UserId("outside"))
            ),
        )

    assert await harness.record(MATCH) is None


# ------------------------------------------------------- the limit on bot matches


async def start_against_random(harness: Harness, who: User = ALICE) -> None:
    await harness.start_match.execute(
        principal(who),
        NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=RANDOM.id)),
    )


@run_async
async def test_a_guest_may_have_only_so_many_matches_against_bots_in_progress() -> None:
    harness = Harness(most_bot_matches=2)
    await start_against_random(harness)
    await start_against_random(harness)

    with pytest.raises(
        TooManyMatchesError, match="already plays 2 matches against bots"
    ):
        await start_against_random(harness)

    assert await harness.record(MatchId("match-3")) is None
    assert len(harness.publisher.published) == 2


@run_async
async def test_the_limit_is_each_guest_s_own() -> None:
    harness = Harness(most_bot_matches=1)
    await start_against_random(harness, ALICE)

    await start_against_random(harness, BOB)

    assert await harness.record(MatchId("match-2")) is not None


@run_async
async def test_hot_seat_matches_are_not_matches_against_bots() -> None:
    harness = Harness(most_bot_matches=1)
    await harness.hot_seat()
    await harness.hot_seat()

    await start_against_random(harness)

    assert await harness.record(MatchId("match-3")) is not None


@run_async
async def test_hot_seat_is_never_refused_by_the_limit() -> None:
    harness = Harness(most_bot_matches=1)
    await start_against_random(harness)

    await harness.hot_seat()

    assert await harness.record(MatchId("match-2")) is not None


@run_async
async def test_a_match_untouched_for_an_hour_is_abandoned_not_in_progress() -> None:
    harness = Harness(most_bot_matches=1)
    await start_against_random(harness)
    harness.clock.advance(ACTIVE_WITHIN - timedelta(seconds=1))
    with pytest.raises(TooManyMatchesError):
        await start_against_random(harness)

    harness.clock.advance(timedelta(seconds=1))
    await start_against_random(harness)

    assert await harness.record(MatchId("match-2")) is not None


@run_async
async def test_a_finished_match_is_not_in_progress() -> None:
    harness = Harness(most_bot_matches=1)
    await start_against_random(harness)
    record = await harness.record(MATCH)
    assert record is not None
    async with harness.database.unit_of_work() as uow:
        await uow.matches.update(replace(record, state=match_over()))
        await uow.commit()

    await start_against_random(harness)

    assert await harness.record(MatchId("match-2")) is not None


@run_async
async def test_concurrent_starts_never_pass_the_limit() -> None:
    harness = Harness(most_bot_matches=3)

    outcomes = await asyncio.gather(
        *(start_against_random(harness) for _ in range(8)), return_exceptions=True
    )

    assert [type(outcome) for outcome in outcomes].count(TooManyMatchesError) == 5
    assert len(harness.publisher.published) == 3


@pytest.mark.parametrize(
    ("most", "within"), [(0, ACTIVE_WITHIN), (1, timedelta(0))], ids=["none", "no time"]
)
def test_the_limits_must_make_sense(most: int, within: timedelta) -> None:
    harness = Harness()

    with pytest.raises(ValueError, match=r"at least one match|positive time"):
        StartMatch(
            unit_of_work=harness.unit_of_work,
            publisher=harness.publisher,
            clock=harness.clock,
            ids=harness.ids,
            catalogue=harness.catalogue,
            most_bot_matches=most,
            active_within=within,
        )
