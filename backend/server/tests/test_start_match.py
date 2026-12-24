"""Starting a match against a bot or in hot-seat: the first command of every match."""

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
    principal,
    run_async,
)
from server_harness import Harness

from backgammon_engine import (
    MatchCreated,
    MatchSettings,
    MatchState,
    Phase,
    SeatId,
    Side,
)
from backgammon_server.application.errors import BotNotFoundError, RoleRequiredError
from backgammon_server.application.identity import User
from backgammon_server.application.ids import MatchId, TurnId, UserId
from backgammon_server.application.matches import (
    MatchRecord,
    MatchSnapshot,
    Player,
    RecordedEvent,
    Seats,
)
from backgammon_server.application.start_match import (
    AgainstBot,
    HotSeat,
    NewMatch,
    Opponent,
)

MATCH = MatchId("match-1")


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

    with pytest.raises(BotNotFoundError, match=f"no bot has id {bot_id}"):
        await harness.start_match.execute(
            principal(ALICE),
            NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=bot_id)),
        )

    assert await harness.record(MATCH) is None
    assert harness.publisher.published == []


def test_a_principal_plays_white_against_a_bot_unless_it_asks_for_black() -> None:
    assert AgainstBot(bot_id=RANDOM.id).side is Side.WHITE
