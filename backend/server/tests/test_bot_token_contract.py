"""The repository contract suite, bot token part: what every store must do (BG-49).

It runs once per backend of ``server_stores.BACKENDS``, like the rest of the contract
suite, and uses the ports only: the bot tokens, and the query that lists the bot users.
"""

from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from server_builders import ALICE, BOB, NOW, RANDOM, a_user, run_async
from server_stores import BACKENDS, StoreBackend

from backgammon_server.application.bot_tokens import BotToken
from backgammon_server.application.errors import (
    BotTokenNotFoundError,
    DuplicateIdError,
)
from backgammon_server.application.identity import UserKind
from backgammon_server.application.ids import BotTokenId, TokenHash
from backgammon_server.application.ports import UnitOfWork, UnitOfWorkFactory

type Write = Callable[[UnitOfWork], Awaitable[object]]
"""A write made through a unit of work's repositories."""

BOT = RANDOM.id
EARLIER = NOW - timedelta(days=1)
LATER = NOW + timedelta(minutes=1)


@pytest.fixture(params=BACKENDS, ids=lambda backend: backend.name)
def store(request: pytest.FixtureRequest) -> StoreBackend:
    backend: StoreBackend = request.param
    return backend


def a_token(
    name: str = "t-1",
    *,
    prefix: str | None = None,
    token_hash: str | None = None,
    created_at: datetime = NOW,
    label: str | None = "laptop",
) -> BotToken:
    """Return a live token of the Random bot, with a prefix and a hash of its own."""
    return BotToken(
        id=BotTokenId(name),
        bot_id=BOT,
        label=label,
        prefix=f"bgb_{name}" if prefix is None else prefix,
        token_hash=TokenHash(f"hash-{name}" if token_hash is None else token_hash),
        created_at=created_at,
    )


def another_token_with_the_same(taken: str, first: BotToken) -> BotToken:
    """Return a token that repeats the id, the prefix or the hash of ``first``."""
    return a_token(
        "t-1" if taken == "id" else "t-2",
        prefix=first.prefix if taken == "prefix" else None,
        token_hash=first.token_hash if taken == "hash" else None,
    )


async def write_and_commit(uow: UnitOfWork, *writes: Write) -> None:
    """Make the writes through ``uow``, then commit it."""
    for write in writes:
        await write(uow)
    await uow.commit()


async def commit_writes(unit_of_work: UnitOfWorkFactory, *writes: Write) -> None:
    """Make the writes in a new unit of work, and commit it."""
    async with unit_of_work() as uow:
        await write_and_commit(uow, *writes)


async def add_tokens(unit_of_work: UnitOfWorkFactory, *tokens: BotToken) -> None:
    """Store each token, in a unit of work of its own."""
    for token in tokens:
        await commit_writes(unit_of_work, _adding(token))


def _adding(token: BotToken) -> Write:
    async def add(uow: UnitOfWork) -> None:
        await uow.bot_tokens.add(token)

    return add


def _revoking(token: BotToken, at: datetime) -> Write:
    async def revoke(uow: UnitOfWork) -> None:
        await uow.bot_tokens.revoke(token.id, at=at)

    return revoke


def _touching(token: BotToken, at: datetime) -> Write:
    async def touch(uow: UnitOfWork) -> None:
        await uow.bot_tokens.touch(token.id, at=at)

    return touch


@run_async
async def test_a_token_reads_back_by_its_hash_and_by_its_prefix(
    store: StoreBackend,
) -> None:
    token = a_token(label=None)
    async with store.open() as unit_of_work:
        await add_tokens(unit_of_work, token)

        async with unit_of_work() as uow:
            assert await uow.bot_tokens.by_hash(token.token_hash) == token
            assert await uow.bot_tokens.by_prefix(token.prefix) == token
            assert await uow.bot_tokens.by_hash(TokenHash("nope")) is None
            assert await uow.bot_tokens.by_prefix("bgb_nope") is None
            assert await uow.bot_tokens.all() == (token,)


@pytest.mark.parametrize("taken", ["id", "prefix", "hash"])
@run_async
async def test_a_tokens_id_prefix_and_hash_are_each_stored_once(
    store: StoreBackend, taken: str
) -> None:
    first = a_token()
    async with store.open() as unit_of_work:
        await add_tokens(unit_of_work, first)

        with pytest.raises(DuplicateIdError) as refused:
            await add_tokens(unit_of_work, another_token_with_the_same(taken, first))

        assert first.token_hash not in str(refused.value)
        assert first.prefix not in str(refused.value)


@pytest.mark.parametrize("taken", ["id", "prefix", "hash"])
@run_async
async def test_two_writers_of_one_token_key_cannot_both_commit(
    store: StoreBackend, taken: str
) -> None:
    first = a_token()
    async with (
        store.open() as unit_of_work,
        unit_of_work() as winner,
        unit_of_work() as loser,
    ):
        await winner.bot_tokens.add(first)
        await loser.bot_tokens.add(another_token_with_the_same(taken, first))
        await winner.commit()
        with pytest.raises(DuplicateIdError):
            await loser.commit()


@run_async
async def test_a_failed_token_commit_writes_nothing_of_the_unit_of_work(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        await add_tokens(unit_of_work, a_token())

        async def add_alice(uow: UnitOfWork) -> None:
            await uow.users.add(ALICE)

        with pytest.raises(DuplicateIdError):
            await commit_writes(
                unit_of_work,
                add_alice,
                _adding(a_token("t-2", prefix="bgb_t-1")),
            )

        async with unit_of_work() as uow:
            assert await uow.users.get(ALICE.id) is None
            assert [token.id for token in await uow.bot_tokens.all()] == ["t-1"]


@run_async
async def test_the_tokens_are_listed_oldest_first_by_creation_then_by_id(
    store: StoreBackend,
) -> None:
    async with store.open() as unit_of_work:
        async with unit_of_work() as uow:
            assert await uow.bot_tokens.all() == ()
        await add_tokens(
            unit_of_work,
            a_token("t-b"),
            a_token("t-a"),
            a_token("t-z", created_at=EARLIER),
        )

        async with unit_of_work() as uow:
            listed = await uow.bot_tokens.all()

    assert [token.id for token in listed] == ["t-z", "t-a", "t-b"]


@run_async
async def test_a_revocation_is_recorded_once_and_keeps_its_first_time(
    store: StoreBackend,
) -> None:
    token = a_token()
    async with store.open() as unit_of_work:
        await add_tokens(unit_of_work, token)

        await commit_writes(unit_of_work, _revoking(token, LATER))
        await commit_writes(unit_of_work, _revoking(token, LATER + timedelta(hours=1)))

        async with unit_of_work() as uow:
            stored = await uow.bot_tokens.by_hash(token.token_hash)

    assert stored == replace(token, revoked_at=LATER)


@run_async
async def test_a_use_is_recorded_and_the_latest_time_stays(
    store: StoreBackend,
) -> None:
    token = a_token()
    later_still = LATER + timedelta(minutes=5)
    async with store.open() as unit_of_work:
        await add_tokens(unit_of_work, token)

        for at in (LATER, later_still, EARLIER):
            await commit_writes(unit_of_work, _touching(token, at))

        async with unit_of_work() as uow:
            stored = await uow.bot_tokens.by_prefix(token.prefix)

    assert stored == replace(token, last_used_at=later_still)


@run_async
async def test_revoking_or_using_an_unknown_token_fails(store: StoreBackend) -> None:
    async with store.open() as unit_of_work, unit_of_work() as uow:
        with pytest.raises(BotTokenNotFoundError):
            await uow.bot_tokens.revoke(BotTokenId("nope"), at=NOW)
        with pytest.raises(BotTokenNotFoundError):
            await uow.bot_tokens.touch(BotTokenId("nope"), at=NOW)


@run_async
async def test_a_use_from_a_stale_read_never_undoes_a_revocation(
    store: StoreBackend,
) -> None:
    token = a_token()
    async with store.open() as unit_of_work:
        await add_tokens(unit_of_work, token)

        async with unit_of_work() as verifier, unit_of_work() as operator:
            seen = await verifier.bot_tokens.by_hash(token.token_hash)
            assert seen is not None
            assert not seen.is_revoked
            await write_and_commit(operator, _revoking(token, LATER))
            await write_and_commit(verifier, _touching(token, LATER))

        async with unit_of_work() as uow:
            stored = await uow.bot_tokens.by_hash(token.token_hash)

    assert stored == replace(token, revoked_at=LATER, last_used_at=LATER)


@run_async
async def test_a_unit_of_work_reads_its_own_token_writes_and_no_other_sees_them(
    store: StoreBackend,
) -> None:
    token = a_token()
    async with store.open() as unit_of_work:
        async with unit_of_work() as writer:
            await writer.bot_tokens.add(token)
            await writer.bot_tokens.touch(token.id, at=NOW)
            await writer.bot_tokens.revoke(token.id, at=LATER)

            mine = replace(token, last_used_at=NOW, revoked_at=LATER)
            assert await writer.bot_tokens.by_hash(token.token_hash) == mine
            assert await writer.bot_tokens.by_prefix(token.prefix) == mine
            assert await writer.bot_tokens.all() == (mine,)
            async with unit_of_work() as reader:
                assert await reader.bot_tokens.by_hash(token.token_hash) is None
                assert await reader.bot_tokens.all() == ()

        async with unit_of_work() as uow:
            assert await uow.bot_tokens.all() == ()


@run_async
async def test_a_unit_of_work_reads_its_own_changes_to_a_stored_token(
    store: StoreBackend,
) -> None:
    token = a_token()
    async with store.open() as unit_of_work:
        await add_tokens(unit_of_work, token)

        async with unit_of_work() as writer:
            await writer.bot_tokens.revoke(token.id, at=LATER)
            await writer.bot_tokens.touch(token.id, at=NOW)

            mine = replace(token, last_used_at=NOW, revoked_at=LATER)
            assert await writer.bot_tokens.by_hash(token.token_hash) == mine
            assert await writer.bot_tokens.by_prefix(token.prefix) == mine
            assert await writer.bot_tokens.all() == (mine,)
            async with unit_of_work() as reader:
                assert await reader.bot_tokens.all() == (token,)


@run_async
async def test_the_bots_are_the_users_of_kind_bot_oldest_first(
    store: StoreBackend,
) -> None:
    older = replace(a_user("bot-b", kind=UserKind.BOT), created_at=EARLIER)
    same_time_a = a_user("bot-a", kind=UserKind.BOT)
    same_time_c = a_user("bot-c", kind=UserKind.BOT)

    async def add_all(uow: UnitOfWork) -> None:
        for user in (ALICE, same_time_c, older, BOB):
            await uow.users.add(user)

    async with store.open() as unit_of_work:
        async with unit_of_work() as uow:
            assert await uow.users.bots() == ()
        await commit_writes(unit_of_work, add_all)

        async with unit_of_work() as uow:
            await uow.users.add(same_time_a)
            staged = await uow.users.bots()
            async with unit_of_work() as other:
                committed = await other.users.bots()

    assert staged == (older, same_time_a, same_time_c)
    assert committed == (older, same_time_c)


@run_async
async def test_a_unit_of_work_finds_stored_and_staged_tokens_side_by_side(
    store: StoreBackend,
) -> None:
    stored, second, third = a_token("t-1"), a_token("t-2"), a_token("t-3")
    async with store.open() as unit_of_work:
        await add_tokens(unit_of_work, stored)

        async with unit_of_work() as uow:
            await uow.bot_tokens.add(second)
            await uow.bot_tokens.add(third)

            assert await uow.bot_tokens.by_hash(stored.token_hash) == stored
            assert await uow.bot_tokens.by_prefix(stored.prefix) == stored
            assert await uow.bot_tokens.by_hash(third.token_hash) == third
            assert await uow.bot_tokens.by_prefix(second.prefix) == second
            assert await uow.bot_tokens.by_hash(TokenHash("nope")) is None
            assert await uow.bot_tokens.by_prefix("bgb_nope") is None
            assert [token.id for token in await uow.bot_tokens.all()] == [
                "t-1",
                "t-2",
                "t-3",
            ]
            await uow.commit()

        async with unit_of_work() as uow:
            assert len(await uow.bot_tokens.all()) == 3
