"""The catalogue port's use case, and the one way to seat a catalogue bot (spec BG-63).

``seat_of`` is what a guest's match and an outside bot's match both call, and what a
match between two catalogue bots will call twice (spec Q009): it knows nothing of who
sits opposite.
"""

from datetime import date

import pytest
from server_builders import RANDOM, run_async
from server_fakes import FakeCatalogue

from backgammon_server.application import (
    BotNotFoundError,
    BotRating,
    BotUnavailableError,
    CatalogueBot,
    ListBotCatalogue,
    PubEvalRecord,
    RatingsRun,
    SeatOptions,
    UserId,
    seat_of,
)

HEURISTIC = UserId("bot-heuristic")
TD = UserId("bot-td-1ply")
RATING = BotRating(
    fibs_rating=1600.0,
    matches_played=10,
    matches_won=6,
    vs_pubeval=PubEvalRecord(games=100, points_per_game=0.5, low=0.4, high=0.6),
)
RUN = RatingsRun(
    as_of=date(2026, 12, 25),
    match_length=5,
    matches=1500,
    matches_per_pair=100,
    cube=True,
)


@run_async
async def test_listing_the_catalogue_returns_the_bots_and_the_run_of_the_ratings() -> (
    None
):
    catalogue = FakeCatalogue(RANDOM.id, HEURISTIC, TD, ratings={TD: RATING}, run=RUN)

    listing = await ListBotCatalogue(catalogue=catalogue).execute()

    bots = listing.bots
    assert [bot.id for bot in bots] == [RANDOM.id, HEURISTIC, TD]
    assert [bot.rung for bot in bots] == [1, 2, 3]
    assert bots[2].rating == RATING
    assert bots[0].rating is None
    assert listing.ratings_run == RUN


@run_async
async def test_a_catalogue_without_a_report_lists_no_run() -> None:
    listing = await ListBotCatalogue(catalogue=FakeCatalogue(RANDOM.id)).execute()

    assert listing.ratings_run is None


@run_async
async def test_an_available_bot_of_the_catalogue_is_seated() -> None:
    catalogue = FakeCatalogue(RANDOM.id, TD)

    bot = await seat_of(catalogue, TD)

    assert isinstance(bot, CatalogueBot)
    assert (bot.id, bot.rung, bot.available) == (TD, 2, True)


@run_async
async def test_an_id_the_catalogue_does_not_hold_is_refused_with_the_ids_it_holds() -> (
    None
):
    catalogue = FakeCatalogue(RANDOM.id, HEURISTIC)

    with pytest.raises(BotNotFoundError) as refused:
        await seat_of(catalogue, UserId("alice"))

    message = str(refused.value)
    assert "no built-in bot has id alice" in message
    assert f"the built-in bots are: {RANDOM.id}, {HEURISTIC}" in message


@run_async
async def test_a_bot_that_cannot_play_now_is_refused_by_name() -> None:
    catalogue = FakeCatalogue(RANDOM.id, TD, unavailable={TD})

    with pytest.raises(
        BotUnavailableError, match=rf"Bot {TD} \({TD}\) is not available"
    ):
        await seat_of(catalogue, TD)


@run_async
async def test_an_unavailable_bot_is_still_listed() -> None:
    catalogue = FakeCatalogue(RANDOM.id, TD, unavailable={TD})

    listing = await ListBotCatalogue(catalogue=catalogue).execute()

    assert [(bot.id, bot.available) for bot in listing.bots] == [
        (RANDOM.id, True),
        (TD, False),
    ]


def test_seat_options_default_to_no_choice() -> None:
    assert SeatOptions().difficulty is None
    assert SeatOptions(difficulty="hard").difficulty == "hard"
