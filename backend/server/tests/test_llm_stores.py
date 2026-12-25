"""The contract of the guards' stores: the usage of the paid calls and the settings.

Spec BG-65, U005: every store behind ``LlmUsageStore`` and ``OperatorSettingsStore``
does the same, in memory and in PostgreSQL 17 (skipped without Docker, failed in CI,
as the repository contract suite is), and the operator's use cases over them.
"""

from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import UTC, datetime, timedelta, timezone
from typing import Protocol

import pytest
from server_builders import run_async
from server_fakes import ManualClock
from server_postgres import POSTGRES

from backgammon_server.application import (
    LLM_KILL_SWITCH,
    CleanUpLlmUsage,
    LlmStatus,
    LlmUsage,
    MatchId,
    OperatorSetting,
    ReadLlmStatus,
    SetLlmSwitch,
    TokenCounts,
    UsageTotal,
)
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.postgres import PostgresDatabase

NOON = datetime(2026, 12, 25, 12, 0, tzinfo=UTC)
DAY = timedelta(days=1)


class Backend(Protocol):
    """A kind of database the contract runs against."""

    name: str

    def open(
        self,
    ) -> AbstractAsyncContextManager[InMemoryDatabase | PostgresDatabase]: ...


class InMemory:
    name = "in-memory"

    @asynccontextmanager
    async def open(self) -> AsyncIterator[InMemoryDatabase | PostgresDatabase]:
        yield InMemoryDatabase()


class Postgres:
    name = "postgresql"

    @asynccontextmanager
    async def open(self) -> AsyncIterator[InMemoryDatabase | PostgresDatabase]:
        url = POSTGRES.database()
        database = PostgresDatabase(url)
        try:
            yield database
        finally:
            await database.dispose()
            POSTGRES.drop(url)


BACKENDS = (InMemory(), Postgres())


@pytest.fixture(params=BACKENDS, ids=lambda backend: backend.name)
def backend(request: pytest.FixtureRequest) -> Backend:
    chosen: Backend = request.param
    return chosen


def a_call(  # noqa: PLR0913 (a record's parts, all keyword-only)
    *,
    at: datetime = NOON,
    cost: float = 0.01,
    model: str = "claude-opus-5-5",
    tokens: TokenCounts | None = None,
    match_id: str | None = "m-1",
    latency_ms: int | None = 1900,
) -> LlmUsage:
    return LlmUsage(
        recorded_at=at,
        provider="anthropic",
        model=model,
        cost_usd=cost,
        outcome="played" if tokens is not None else "deadline",
        match_id=None if match_id is None else MatchId(match_id),
        effort="medium",
        tokens=tokens,
        latency_ms=latency_ms,
    )


# --------------------------------------------------------------------- usage


@run_async
async def test_the_spend_of_a_span_sums_the_calls_recorded_in_it(
    backend: Backend,
) -> None:
    async with backend.open() as database:
        usage = database.llm_usage
        await usage.add(a_call(at=NOON - DAY, cost=1.0))
        await usage.add(a_call(at=NOON, cost=0.25, tokens=TokenCounts(input=1)))
        await usage.add(a_call(at=NOON + timedelta(hours=1), cost=0.125))
        await usage.add(a_call(at=NOON + DAY, cost=2.0))

        spent = await usage.spent(since=NOON, until=NOON + DAY)
        none = await usage.spent(since=NOON + 2 * DAY, until=NOON + 3 * DAY)

    assert spent == pytest.approx(0.375)
    assert none == 0.0


@run_async
async def test_times_are_compared_as_instants_whatever_their_zone(
    backend: Backend,
) -> None:
    paris = timezone(timedelta(hours=1))
    async with backend.open() as database:
        usage = database.llm_usage
        await usage.add(a_call(at=datetime(2026, 12, 26, 0, 30, tzinfo=paris)))

        spent = await usage.spent(
            since=datetime(2026, 12, 25, tzinfo=UTC),
            until=datetime(2026, 12, 26, tzinfo=UTC),
        )

    assert spent == pytest.approx(0.01)


@run_async
async def test_the_totals_count_the_calls_per_model_in_order(backend: Backend) -> None:
    async with backend.open() as database:
        usage = database.llm_usage
        await usage.add(a_call(model="claude-sonnet-5-5", cost=0.02))
        await usage.add(a_call(model="claude-haiku-5-5", cost=0.001))
        await usage.add(a_call(model="claude-sonnet-5-5", cost=0.03, match_id=None))
        await usage.add(a_call(model="claude-opus-5-5", at=NOON - DAY))

        totals = await usage.totals(since=NOON, until=NOON + DAY)

    assert [(total.model, total.calls) for total in totals] == [
        ("claude-haiku-5-5", 1),
        ("claude-sonnet-5-5", 2),
    ]
    assert [total.cost_usd for total in totals] == [
        pytest.approx(0.001),
        pytest.approx(0.05),
    ]
    assert {total.provider for total in totals} == {"anthropic"}


@run_async
async def test_the_clean_up_removes_the_records_before_the_cutoff(
    backend: Backend,
) -> None:
    async with backend.open() as database:
        usage = database.llm_usage
        for days in (100, 91, 90, 1):
            await usage.add(a_call(at=NOON - days * DAY, cost=1.0))

        removed = await usage.remove_before(NOON - 90 * DAY)
        again = await usage.remove_before(NOON - 90 * DAY)
        left = await usage.spent(since=NOON - 365 * DAY, until=NOON)

    assert (removed, again) == (2, 0)
    assert left == pytest.approx(2.0)


@run_async
async def test_a_record_keeps_its_tokens_its_latency_and_its_cost_to_the_micro_dollar(
    backend: Backend,
) -> None:
    tokens = TokenCounts(input=326, output=33, cache_write=1337, cache_read=0)
    async with backend.open() as database:
        usage = database.llm_usage
        await usage.add(a_call(cost=0.008649, tokens=tokens, latency_ms=None))
        await usage.add(a_call(cost=0.000163))

        spent = await usage.spent(since=NOON, until=NOON + DAY)

    assert spent == pytest.approx(0.008812, abs=1e-9)


# --------------------------------------------------------------------- settings


@run_async
async def test_a_setting_is_none_until_it_is_set_then_its_last_value(
    backend: Backend,
) -> None:
    async with backend.open() as database:
        settings = database.operator_settings
        before = await settings.get(LLM_KILL_SWITCH)
        await settings.put(
            OperatorSetting(key=LLM_KILL_SWITCH, value="true", updated_at=NOON)
        )
        first = await settings.get(LLM_KILL_SWITCH)
        later = NOON + timedelta(minutes=5)
        await settings.put(
            OperatorSetting(key=LLM_KILL_SWITCH, value="false", updated_at=later)
        )
        second = await settings.get(LLM_KILL_SWITCH)
        other = await settings.get("another_key")

    assert before is None
    assert first == OperatorSetting(key=LLM_KILL_SWITCH, value="true", updated_at=NOON)
    assert second == OperatorSetting(
        key=LLM_KILL_SWITCH, value="false", updated_at=later
    )
    assert other is None


# --------------------------------------------------------------------- operator


@run_async
async def test_the_operator_turns_the_switch_off_and_on_again(backend: Backend) -> None:
    clock = ManualClock(NOON)
    async with backend.open() as database:
        settings = database.operator_settings
        switch = SetLlmSwitch(settings=settings, clock=clock)

        off = await switch.execute(on=True)
        clock.advance(timedelta(minutes=1))
        on = await switch.execute(on=False)
        stored = await settings.get(LLM_KILL_SWITCH)

    assert off == OperatorSetting(key=LLM_KILL_SWITCH, value="true", updated_at=NOON)
    assert stored == on
    assert on.value == "false"


@run_async
async def test_the_status_is_the_switch_and_the_utc_day_s_calls(
    backend: Backend,
) -> None:
    clock = ManualClock(NOON)
    async with backend.open() as database:
        usage = database.llm_usage
        await usage.add(a_call(cost=0.25))
        await usage.add(a_call(cost=1.0, at=NOON - DAY))
        read = ReadLlmStatus(
            settings=database.operator_settings, usage=usage, clock=clock
        )
        unset = await read.execute()
        await SetLlmSwitch(settings=database.operator_settings, clock=clock).execute(
            on=True
        )
        status = await read.execute()

    assert unset.switch is None
    assert status == LlmStatus(
        switch=OperatorSetting(key=LLM_KILL_SWITCH, value="true", updated_at=NOON),
        day=NOON.date(),
        totals=(
            UsageTotal(
                provider="anthropic",
                model="claude-opus-5-5",
                calls=1,
                cost_usd=pytest.approx(0.25),  # type: ignore[arg-type]
            ),
        ),
    )
    assert status.spent_usd == pytest.approx(0.25)


@run_async
async def test_the_clean_up_counts_back_the_retention_from_now(
    backend: Backend,
) -> None:
    async with backend.open() as database:
        usage = database.llm_usage
        await usage.add(a_call(at=NOON - 91 * DAY))
        await usage.add(a_call(at=NOON - 89 * DAY))
        clean_up = CleanUpLlmUsage(
            usage=usage, clock=ManualClock(NOON), retention=90 * DAY
        )

        removed = await clean_up.execute()
        left = await usage.spent(since=NOON - 365 * DAY, until=NOON)

    assert removed == 1
    assert left == pytest.approx(0.01)


def test_a_retention_is_a_positive_time() -> None:
    with pytest.raises(ValueError, match="positive"):
        CleanUpLlmUsage(
            usage=InMemoryDatabase().llm_usage,
            clock=ManualClock(NOON),
            retention=timedelta(0),
        )
