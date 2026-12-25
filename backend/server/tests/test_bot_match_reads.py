"""A bot's list of matches, one match in detail, and the operator's set-up, on every
store (spec BG-60, U002).

Each test runs on the in-memory store and on PostgreSQL (``server_stores.BACKENDS``),
through the use cases' ports only. Every bot here is an outside bot, so both seats of a
match are client seats and a match between games waits on both for ``ready``.
"""

from dataclasses import replace
from datetime import timedelta

import pytest
from server_bot_api import OTHER_BOT, SPARRING
from server_bot_reads import (
    OTHER_PLAYS,
    SPARRING_PLAYS,
    STORE_USERS,
    BotReads,
    bot_reads,
)
from server_builders import ALICE, FIVE_POINTS, NOW, RANDOM, principal, run_async
from server_stores import BACKENDS, StoreBackend

import backgammon_protocol as wire
from backgammon_engine import MatchSettings, Phase, Side
from backgammon_server.application.bot_matches import BotMatchPage
from backgammon_server.application.bot_tokens import BotToken
from backgammon_server.application.errors import (
    BotNotFoundError,
    BotRetiredError,
    InvalidBotMatchError,
    MatchNotFoundError,
    RoleRequiredError,
)
from backgammon_server.application.history import MAX_PAGE_SIZE, MatchResult
from backgammon_server.application.ids import BotTokenId, MatchId, TokenHash, UserId
from backgammon_server.application.matches import Player
from backgammon_server.application.set_up_bot_match import (
    MAX_MATCH_LENGTH,
    SetUpBotMatch,
)
from backgammon_server.application.start_match import record_new_match


@pytest.fixture(params=BACKENDS, ids=lambda backend: backend.name)
def store(request: pytest.FixtureRequest) -> StoreBackend:
    backend: StoreBackend = request.param
    return backend


async def seeded(reads: BotReads) -> BotReads:
    """Store the users the tests need, and return the reads."""
    await reads.seed(*STORE_USERS)
    return reads


# --------------------------------------------------------------------- the list


@run_async
async def test_a_bot_without_a_match_lists_an_empty_page(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))

        page = await reads.list_matches.execute(SPARRING_PLAYS)

    assert page == BotMatchPage(matches=(), next_cursor=None)


@run_async
async def test_the_list_says_who_plays_what_and_what_the_bot_owes(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))
        match = await reads.record()

        (line,) = (await reads.list_matches.execute(SPARRING_PLAYS)).matches
        (other,) = (await reads.list_matches.execute(OTHER_PLAYS)).matches
        await reads.sessions.close()

    assert line.summary.entry.match_id == match
    assert (line.side, line.opponent.user_id) == (Side.WHITE, OTHER_BOT.id)
    assert (other.side, other.opponent.user_id) == (Side.BLACK, SPARRING.id)
    assert line.summary.entry.length == FIVE_POINTS.length
    assert not line.summary.finished
    assert line.summary.result is None
    assert line.owes_decision
    assert other.owes_decision


@run_async
async def test_the_list_is_newest_first_and_pages_by_keyset(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))
        oldest = await reads.record()
        middle = await reads.record()
        newest = await reads.record()

        first = await reads.list_matches.execute(SPARRING_PLAYS, limit=2)
        newer = await reads.record()
        second = await reads.list_matches.execute(
            SPARRING_PLAYS, limit=2, after=first.next_cursor
        )
        await reads.sessions.close()

    assert [line.summary.entry.match_id for line in first.matches] == [newest, middle]
    assert first.next_cursor is not None
    assert [line.summary.entry.match_id for line in second.matches] == [oldest]
    assert second.next_cursor is None
    assert newer not in [line.summary.entry.match_id for line in second.matches]


@run_async
async def test_a_finished_match_says_who_won_and_owes_nothing(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))
        match = await reads.record()
        await reads.finish(match)

        (white,) = (await reads.list_matches.execute(SPARRING_PLAYS)).matches
        (black,) = (await reads.list_matches.execute(OTHER_PLAYS)).matches

    assert white.summary.finished
    assert white.summary.result is MatchResult.WON
    assert black.summary.result is MatchResult.LOST
    assert not white.owes_decision
    assert not black.owes_decision
    assert white.summary.finished_at == reads.clock.now()


@run_async
async def test_a_bot_lists_its_own_matches_and_nobody_else_s(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))
        async with unit_of_work() as uow:
            await record_new_match(
                uow,
                match_id=MatchId("m-guest"),
                settings=FIVE_POINTS,
                white=Player.of(ALICE),
                black=Player.of(OTHER_BOT),
                now=NOW,
            )
            await uow.commit()
        mine = await reads.record(SPARRING, RANDOM)

        page = await reads.list_matches.execute(SPARRING_PLAYS)
        others = await reads.list_matches.execute(OTHER_PLAYS)
        await reads.sessions.close()

    assert [line.summary.entry.match_id for line in page.matches] == [mine]
    assert [line.summary.entry.match_id for line in others.matches] == [
        MatchId("m-guest")
    ]


@pytest.mark.parametrize("limit", [0, MAX_PAGE_SIZE + 1])
@run_async
async def test_a_page_lists_one_to_a_hundred_matches(
    store: StoreBackend, limit: int
) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))

        with pytest.raises(ValueError, match="a page lists 1 to 100 matches"):
            await reads.list_matches.execute(SPARRING_PLAYS, limit=limit)


@run_async
async def test_a_person_may_not_list_a_bot_s_matches(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))

        with pytest.raises(RoleRequiredError, match="is a person"):
            await reads.list_matches.execute(principal(ALICE))


@run_async
async def test_a_bot_that_may_not_play_may_not_list_matches(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))
        benched = replace(SPARRING_PLAYS, roles=frozenset())

        with pytest.raises(RoleRequiredError, match="needs the player role"):
            await reads.list_matches.execute(benched)


# --------------------------------------------------------------------- the detail


@run_async
async def test_the_detail_carries_the_decision_the_bot_owes(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))
        match = await reads.record()

        report = await reads.get_match.execute(SPARRING_PLAYS, match)
        await reads.sessions.close()

    assert report.line.summary.entry.match_id == match
    assert report.line.owes_decision
    assert report.decision is not None
    assert (report.decision.match_id, report.decision.side) == (match, Side.WHITE)
    assert report.decision.turn_id == report.version == 1
    assert report.state.phase is Phase.GAME_OVER


@run_async
async def test_a_finished_match_in_detail_has_its_result_and_no_decision(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))
        match = await reads.record()
        await reads.finish(match)

        report = await reads.get_match.execute(OTHER_PLAYS, match)

    assert report.decision is None
    assert not report.line.owes_decision
    assert report.line.summary.result is MatchResult.LOST
    assert report.state.phase is Phase.MATCH_OVER
    assert report.state.winner is Side.WHITE


@run_async
async def test_another_bot_s_match_and_no_match_are_refused_alike(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))
        strangers = await reads.record(OTHER_BOT, RANDOM)
        async with unit_of_work() as uow:
            await record_new_match(
                uow,
                match_id=MatchId("m-guest"),
                settings=FIVE_POINTS,
                white=Player.of(ALICE),
                black=Player.of(OTHER_BOT),
                now=NOW,
            )
            await uow.commit()
        messages = []
        for match in (strangers, MatchId("m-guest"), MatchId("m-nothing")):
            with pytest.raises(MatchNotFoundError) as refused:
                await reads.get_match.execute(SPARRING_PLAYS, match)
            messages.append(str(refused.value).replace(match, "<id>"))

    assert len(set(messages)) == 1
    assert "bot-sparring" not in messages[0]


@run_async
async def test_a_person_may_not_read_a_bot_match_in_detail(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))
        match = await reads.record(ALICE, OTHER_BOT)

        with pytest.raises(RoleRequiredError, match="is a person"):
            await reads.get_match.execute(principal(ALICE), match)


# --------------------------------------------------------------------- the operator


def a_token(bot: UserId, name: str, *, revoked: bool = False) -> BotToken:
    """Return a token of ``bot``, revoked or live."""
    return BotToken(
        id=BotTokenId(name),
        bot_id=bot,
        label=None,
        prefix=f"bgb_{name}",
        token_hash=TokenHash(f"hash-{name}"),
        created_at=NOW,
        revoked_at=NOW + timedelta(hours=1) if revoked else None,
    )


async def give(reads: BotReads, *tokens: BotToken) -> None:
    """Store tokens, as the operator issues them."""
    async with reads.unit_of_work() as uow:
        for token in tokens:
            await uow.bot_tokens.add(token)
        await uow.commit()


@run_async
async def test_the_operator_sets_up_a_match_between_two_outside_bots(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))
        await give(reads, a_token(SPARRING.id, "one"), a_token(OTHER_BOT.id, "two"))

        made = await reads.set_up.execute(SPARRING.id, OTHER_BOT.id, FIVE_POINTS)

        async with unit_of_work() as uow:
            record = await uow.matches.get(made.snapshot.match_id)
            waiting = await uow.matches.unfinished(user_id=SPARRING.id)
            events = await uow.matches.events(made.snapshot.match_id)
        (line,) = (await reads.list_matches.execute(OTHER_PLAYS)).matches
        await reads.sessions.close()

    snapshot = made.snapshot
    assert (snapshot.white.user_id, snapshot.black.user_id) == (
        SPARRING.id,
        OTHER_BOT.id,
    )
    assert snapshot.version == 1
    assert snapshot.state.phase is Phase.GAME_OVER
    assert made.tokenless == ()
    assert record is not None
    assert (record.seats.white, record.seats.black) == (SPARRING.id, OTHER_BOT.id)
    assert waiting == (snapshot.match_id,)
    assert [recorded.seq for recorded in events] == [1]
    assert line.summary.entry.match_id == snapshot.match_id
    assert line.owes_decision


@run_async
async def test_a_bot_without_a_token_yet_is_allowed_and_named(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))
        await give(reads, a_token(SPARRING.id, "one"))

        made = await reads.set_up.execute(SPARRING.id, OTHER_BOT.id, FIVE_POINTS)

    assert [player.user_id for player in made.tokenless] == [OTHER_BOT.id]


@run_async
async def test_a_built_in_bot_holds_no_token_and_is_never_named_for_one(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))

        made = await reads.set_up.execute(RANDOM.id, SPARRING.id, FIVE_POINTS)

    assert made.snapshot.white.user_id == RANDOM.id
    assert [player.user_id for player in made.tokenless] == [SPARRING.id]


@run_async
async def test_a_retired_bot_is_refused_and_nothing_is_stored(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))
        await give(
            reads,
            a_token(SPARRING.id, "old", revoked=True),
            a_token(SPARRING.id, "older", revoked=True),
        )

        with pytest.raises(BotRetiredError, match=r"every token of .* is revoked"):
            await reads.set_up.execute(SPARRING.id, OTHER_BOT.id, FIVE_POINTS)

        async with unit_of_work() as uow:
            assert await uow.matches.unfinished() == ()


@run_async
async def test_a_bot_with_a_live_token_among_revoked_ones_is_not_retired(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))
        await give(
            reads,
            a_token(SPARRING.id, "old", revoked=True),
            a_token(SPARRING.id, "new"),
        )

        made = await reads.set_up.execute(SPARRING.id, OTHER_BOT.id, FIVE_POINTS)

    assert [player.user_id for player in made.tokenless] == [OTHER_BOT.id]


@run_async
async def test_a_bot_does_not_play_itself(store: StoreBackend) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))

        with pytest.raises(InvalidBotMatchError, match="two different bots"):
            await reads.set_up.execute(SPARRING.id, SPARRING.id, FIVE_POINTS)


@pytest.mark.parametrize("unknown", ["bot-nobody", ALICE.id])
@run_async
async def test_an_id_that_is_no_bot_is_refused(
    store: StoreBackend, unknown: UserId
) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))

        for white, black in ((unknown, SPARRING.id), (SPARRING.id, unknown)):
            with pytest.raises(BotNotFoundError, match="no bot has this id"):
                await reads.set_up.execute(white, black, FIVE_POINTS)

        async with unit_of_work() as uow:
            assert await uow.matches.unfinished() == ()


@run_async
async def test_two_built_in_bots_play_in_the_arena_not_here(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))
        both = SetUpBotMatch(
            unit_of_work=unit_of_work,
            clock=reads.clock,
            ids=reads.ids,
            built_in=frozenset({RANDOM.id, OTHER_BOT.id}),
        )

        with pytest.raises(InvalidBotMatchError, match="backgammon-arena"):
            await both.execute(RANDOM.id, OTHER_BOT.id, FIVE_POINTS)


@run_async
async def test_a_match_is_set_up_to_at_most_what_the_wire_can_write(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        reads = await seeded(bot_reads(unit_of_work))
        longest = MatchSettings(length=MAX_MATCH_LENGTH, crawford=True, jacoby=False)
        too_long = MatchSettings(
            length=MAX_MATCH_LENGTH + 1, crawford=True, jacoby=False
        )

        await reads.set_up.execute(SPARRING.id, OTHER_BOT.id, longest)
        with pytest.raises(InvalidBotMatchError, match="at most 64 points"):
            await reads.set_up.execute(SPARRING.id, OTHER_BOT.id, too_long)


def test_the_longest_match_is_the_wire_s() -> None:
    assert MAX_MATCH_LENGTH == wire.MAX_MATCH_LENGTH
