"""The guards of the paid models: the live switch, the daily budget and the recorder.

Spec BG-65, U002: the switch read live and cached, the budget's UTC day with a manual
clock, the spend before the start, the reservations, "would exceed", a store that
fails, the guard in every combination of switch and budget, and the record written off
the decision's path.
"""

import asyncio
import dataclasses
import logging
from datetime import UTC, datetime, timedelta

import pytest
from server_builders import run_async
from server_fakes import ManualClock

from backgammon_server.application import (
    LLM_KILL_SWITCH,
    SWITCH_REFRESH,
    DailyBudget,
    FallbackNotice,
    KillSwitch,
    LlmGuard,
    LlmUsage,
    MatchId,
    OperatorSetting,
    TokenCounts,
    UsageRecorder,
    UsageTotal,
    UserId,
    day_of,
    switch_value,
)
from backgammon_server.infrastructure.memory import (
    InMemoryLlmUsageStore,
    InMemoryOperatorSettingsStore,
)

MORNING = datetime(2026, 12, 25, 9, 0, tzinfo=UTC)
"""A morning of the budget's UTC day."""

BEFORE_MIDNIGHT = datetime(2026, 12, 25, 23, 59, 30, tzinfo=UTC)
AFTER_MIDNIGHT = datetime(2026, 12, 26, 0, 0, 30, tzinfo=UTC)


def a_call(
    cost: float, at: datetime = MORNING, model: str = "claude-opus-5-5"
) -> LlmUsage:
    return LlmUsage(
        recorded_at=at,
        provider="anthropic",
        model=model,
        cost_usd=cost,
        outcome="played",
        match_id=MatchId("m-1"),
        effort="medium",
        tokens=TokenCounts(input=300, output=100, cache_read=1300),
        latency_ms=2100,
    )


class FailingSettings:
    """Operator settings whose store cannot be reached."""

    async def get(self, key: str) -> OperatorSetting | None:
        msg = f"the database does not answer for {key}"
        raise ConnectionError(msg)

    async def put(self, setting: OperatorSetting) -> None:
        raise ConnectionError(setting.key)


class FailingUsage(InMemoryLlmUsageStore):
    """A usage store that cannot be read, or written, while it is down."""

    def __init__(self) -> None:
        super().__init__()
        self.down = True

    async def spent(self, *, since: datetime, until: datetime) -> float:
        if self.down:
            msg = "the database does not answer"
            raise ConnectionError(msg)
        return await super().spent(since=since, until=until)

    async def add(self, usage: LlmUsage) -> None:
        if self.down:
            msg = "the database does not answer"
            raise ConnectionError(msg)
        await super().add(usage)


def switched(value: str, at: datetime = MORNING) -> OperatorSetting:
    return OperatorSetting(key=LLM_KILL_SWITCH, value=value, updated_at=at)


# --------------------------------------------------------------------- values


def test_the_budget_s_day_is_the_utc_day() -> None:
    late = datetime(2026, 12, 25, 22, 30, tzinfo=UTC) + timedelta(hours=2)

    assert day_of(late) == late.date()
    assert day_of(MORNING) == MORNING.date()


def test_the_switch_is_stored_as_true_or_false() -> None:
    assert (switch_value(on=True), switch_value(on=False)) == ("true", "false")


def test_a_call_cannot_cost_less_than_nothing() -> None:
    with pytest.raises(ValueError, match="zero or more"):
        a_call(-0.01)
    with pytest.raises(ValueError, match="zero or more"):
        a_call(float("nan"))


@pytest.mark.parametrize(
    "value",
    [
        a_call(0.01),
        TokenCounts(),
        UsageTotal(provider="anthropic", model="m", calls=1, cost_usd=0.1),
        switched("true"),
        FallbackNotice(match_id=None, bot_id=UserId("b"), reason="switched_off"),
    ],
    ids=["usage", "tokens", "total", "setting", "notice"],
)
def test_the_values_are_frozen(value: object) -> None:
    field = dataclasses.fields(value)[0].name  # type: ignore[arg-type]

    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(value, field, None)


# --------------------------------------------------------------------- the switch


@run_async
async def test_until_the_operator_sets_it_the_switch_has_its_initial_value() -> None:
    clock = ManualClock(MORNING)
    store = InMemoryOperatorSettingsStore()

    on = KillSwitch(settings=store, clock=clock, initial=True)
    off = KillSwitch(settings=store, clock=clock, initial=False)

    assert (await on.is_on(), await off.is_on()) == (True, False)
    assert (on.on, off.on) == (True, False)


@run_async
async def test_the_operator_s_setting_wins_over_the_initial_value() -> None:
    clock = ManualClock(MORNING)
    store = InMemoryOperatorSettingsStore()
    await store.put(switched("false"))
    switch = KillSwitch(settings=store, clock=clock, initial=True)

    assert await switch.is_on() is False


@run_async
async def test_the_switch_is_read_again_once_its_value_is_stale() -> None:
    clock = ManualClock(MORNING)
    store = InMemoryOperatorSettingsStore()
    switch = KillSwitch(settings=store, clock=clock, initial=False)
    assert await switch.is_on() is False

    await store.put(switched("true"))
    clock.advance(SWITCH_REFRESH - timedelta(milliseconds=1))
    still = await switch.is_on()
    clock.advance(timedelta(milliseconds=1))
    now = await switch.is_on()

    assert (still, now) == (False, True)


@run_async
async def test_a_switch_that_cannot_be_read_keeps_its_last_value(
    caplog: pytest.LogCaptureFixture,
) -> None:
    switch = KillSwitch(
        settings=FailingSettings(), clock=ManualClock(MORNING), initial=True
    )

    with caplog.at_level(logging.ERROR):
        assert await switch.is_on() is True

    assert "the kill switch cannot be read; it stays on" in caplog.text


@run_async
async def test_a_switch_that_holds_another_word_counts_as_on(
    caplog: pytest.LogCaptureFixture,
) -> None:
    store = InMemoryOperatorSettingsStore()
    await store.put(switched("maybe"))
    switch = KillSwitch(settings=store, clock=ManualClock(MORNING), initial=False)

    with caplog.at_level(logging.WARNING):
        assert await switch.is_on() is True

    assert "'maybe', neither true nor false" in caplog.text


# --------------------------------------------------------------------- the budget


def a_budget(
    usage: InMemoryLlmUsageStore | None = None,
    clock: ManualClock | None = None,
    limit: float = 1.0,
    started_at: datetime | None = None,
) -> DailyBudget:
    return DailyBudget(
        usage=InMemoryLlmUsageStore() if usage is None else usage,
        clock=ManualClock(MORNING) if clock is None else clock,
        limit_usd=limit,
        started_at=started_at,
    )


def test_a_budget_is_zero_or_more_dollars() -> None:
    with pytest.raises(ValueError, match="zero or more"):
        a_budget(limit=-1.0)
    assert a_budget(limit=0.0).limit_usd == 0.0


@run_async
async def test_the_spend_before_the_start_is_read_from_the_store_once_a_day() -> None:
    usage = InMemoryLlmUsageStore()
    await usage.add(a_call(0.30, at=MORNING - timedelta(hours=1)))
    await usage.add(a_call(0.20, at=MORNING - timedelta(days=1)))
    budget = a_budget(usage, ManualClock(MORNING), started_at=MORNING)

    first = await budget.spent_today()
    await usage.add(a_call(5.0, at=MORNING - timedelta(minutes=1)))
    second = await budget.spent_today()

    assert first == second == pytest.approx(0.30)


@run_async
async def test_the_process_s_own_calls_are_counted_as_they_are_recorded() -> None:
    clock = ManualClock(MORNING)
    budget = a_budget(clock=clock, started_at=MORNING - timedelta(days=2))
    assert await budget.spent_today() == 0.0

    budget.add(a_call(0.25, at=clock.now()))
    budget.add(a_call(0.05, at=clock.now()))

    assert await budget.spent_today() == pytest.approx(0.30)


@run_async
async def test_a_new_utc_day_starts_from_nothing() -> None:
    clock = ManualClock(BEFORE_MIDNIGHT)
    budget = a_budget(clock=clock, started_at=BEFORE_MIDNIGHT - timedelta(hours=1))
    budget.add(a_call(0.90, at=BEFORE_MIDNIGHT))
    assert await budget.spent_today() == pytest.approx(0.90)

    clock.advance(AFTER_MIDNIGHT - BEFORE_MIDNIGHT)
    budget.add(a_call(0.10, at=clock.now()))

    assert await budget.spent_today() == pytest.approx(0.10)


@run_async
async def test_a_call_that_ends_after_midnight_counts_for_the_new_day() -> None:
    clock = ManualClock(BEFORE_MIDNIGHT)
    budget = a_budget(clock=clock, started_at=BEFORE_MIDNIGHT - timedelta(hours=1))
    await budget.spent_today()

    budget.add(a_call(0.40, at=AFTER_MIDNIGHT))
    before = await budget.spent_today()
    clock.advance(AFTER_MIDNIGHT - BEFORE_MIDNIGHT)
    after = await budget.spent_today()

    assert before == 0.0
    assert after == pytest.approx(0.40)


@run_async
async def test_a_call_may_start_only_if_the_day_stays_within_the_cap() -> None:
    clock = ManualClock(MORNING)
    budget = a_budget(clock=clock, limit=1.0, started_at=MORNING)
    budget.add(a_call(0.60, at=clock.now()))
    await budget.spent_today()

    assert await budget.allows(0.40)
    assert not await budget.allows(0.41)
    assert budget.reserve(0.41) is None
    assert budget.reserve(0.40) is not None


@run_async
async def test_the_calls_in_flight_hold_their_bounds_until_they_end() -> None:
    budget = a_budget(limit=1.0, started_at=MORNING)
    await budget.spent_today()

    first = budget.reserve(0.42)
    second = budget.reserve(0.42)
    third = budget.reserve(0.42)
    assert first is not None
    assert second is not None
    assert third is None
    assert budget.reserved_usd == pytest.approx(0.84)

    budget.release(first)
    budget.release(first)

    assert budget.reserved_usd == pytest.approx(0.42)
    assert budget.reserve(0.42) is not None


@run_async
async def test_a_reservation_waits_for_the_day_s_spend_to_be_read() -> None:
    clock = ManualClock(BEFORE_MIDNIGHT)
    budget = a_budget(clock=clock, started_at=BEFORE_MIDNIGHT)
    assert budget.reserve(0.01) is None

    await budget.spent_today()
    assert budget.reserve(0.01) is not None
    clock.advance(AFTER_MIDNIGHT - BEFORE_MIDNIGHT)

    assert budget.reserve(0.01) is None


@run_async
async def test_a_spend_that_cannot_be_read_is_read_again_next_time() -> None:
    usage = FailingUsage()
    budget = a_budget(usage, started_at=MORNING + timedelta(hours=1))

    with pytest.raises(ConnectionError):
        await budget.spent_today()
    usage.down = False

    assert await budget.spent_today() == 0.0


@run_async
async def test_a_budget_of_nothing_lets_no_call_start() -> None:
    budget = a_budget(limit=0.0)
    await budget.spent_today()

    assert budget.reserve(0.0001) is None


# --------------------------------------------------------------------- the guard


async def a_guard(
    *, switch_on: bool, spent: float, limit: float = 1.0
) -> tuple[LlmGuard, DailyBudget]:
    clock = ManualClock(MORNING)
    budget = a_budget(clock=clock, limit=limit, started_at=MORNING)
    budget.add(a_call(spent, at=clock.now()))
    switch = KillSwitch(
        settings=InMemoryOperatorSettingsStore(), clock=clock, initial=switch_on
    )
    return LlmGuard(switch=switch, budget=budget), budget


@pytest.mark.parametrize(
    ("switch_on", "spent", "expected"),
    [
        (False, 0.0, None),
        (False, 0.9, "budget_spent"),
        (True, 0.0, "switched_off"),
        (True, 0.9, "switched_off"),
    ],
    ids=["open", "budget-spent", "switched-off", "both"],
)
@run_async
async def test_the_guard_says_why_a_call_may_not_start(
    switch_on: bool, spent: float, expected: str | None
) -> None:
    guard, _ = await a_guard(switch_on=switch_on, spent=spent)

    refusal = await guard.refusal(0.2)
    await guard.refresh()
    permit = guard.permit(0.2)

    assert refusal == expected
    assert (permit if isinstance(permit, str) else None) == expected


@run_async
async def test_a_permit_holds_the_call_s_bound_until_it_is_released() -> None:
    guard, budget = await a_guard(switch_on=False, spent=0.0)
    await guard.refresh()

    permit = guard.permit(0.42)
    assert not isinstance(permit, str)
    assert budget.reserved_usd == pytest.approx(0.42)
    guard.release(permit)

    assert budget.reserved_usd == 0.0


@run_async
async def test_a_spend_that_cannot_be_read_refuses_every_call(
    caplog: pytest.LogCaptureFixture,
) -> None:
    clock = ManualClock(MORNING)
    guard = LlmGuard(
        switch=KillSwitch(
            settings=InMemoryOperatorSettingsStore(), clock=clock, initial=False
        ),
        budget=a_budget(FailingUsage(), clock, started_at=MORNING + timedelta(hours=1)),
    )

    with caplog.at_level(logging.ERROR):
        refusal = await guard.refusal(0.01)
        await guard.refresh()
        permit = guard.permit(0.01)

    assert (refusal, permit) == ("budget_spent", "budget_spent")
    assert caplog.text.count("the day's spend cannot be read") == 2


@pytest.mark.parametrize(
    ("switch_on", "spent", "expected"),
    [
        (False, 0.0, "switched_off"),
        (False, 0.9, "switched_off"),
        (True, 0.0, "switched_off"),
    ],
    ids=["open", "budget-spent", "switched-off"],
)
@run_async
async def test_a_provider_switched_off_alone_refuses_whatever_the_rest_says(
    switch_on: bool, spent: float, expected: str
) -> None:
    shared, _ = await a_guard(switch_on=switch_on, spent=spent)
    own = shared.for_provider(off=True)

    refusal = await own.refusal(0.2)
    await own.refresh()
    permit = own.permit(0.2)

    assert refusal == expected
    assert permit == expected


@run_async
async def test_a_provider_not_off_follows_the_shared_switch_and_budget() -> None:
    shared, budget = await a_guard(switch_on=False, spent=0.0)
    own = shared.for_provider(off=False)

    assert own.switch is shared.switch
    assert own.budget is budget
    await own.refresh()
    permit = own.permit(0.42)
    assert not isinstance(permit, str)
    assert budget.reserved_usd == pytest.approx(0.42)  # one cap: the sibling sees it
    assert shared.permit(0.7) == "budget_spent"
    own.release(permit)
    assert budget.reserved_usd == 0.0


@run_async
async def test_a_provider_that_is_off_leaves_the_other_providers_playing() -> None:
    shared, _ = await a_guard(switch_on=False, spent=0.0)
    own = shared.for_provider(off=True)
    await shared.refresh()

    assert await own.refusal(0.2) == "switched_off"
    assert await shared.refusal(0.2) is None
    assert not isinstance(shared.permit(0.2), str)


@run_async
async def test_the_live_switch_stops_a_provider_that_is_not_off() -> None:
    shared, _ = await a_guard(switch_on=True, spent=0.0)

    assert await shared.for_provider(off=False).refusal(0.2) == "switched_off"


# --------------------------------------------------------------------- the recorder


@run_async
async def test_a_record_counts_at_once_and_is_written_in_the_background() -> None:
    usage = InMemoryLlmUsageStore()
    budget = a_budget(usage, started_at=MORNING - timedelta(days=1))
    recorder = UsageRecorder(usage=usage, budget=budget)

    recorder.record(a_call(0.25))
    counted = await budget.spent_today()
    written_at_once = await usage.spent(
        since=MORNING - timedelta(days=1), until=MORNING + timedelta(days=1)
    )
    writing = recorder.writing
    await recorder.close()
    written = await usage.spent(
        since=MORNING - timedelta(days=1), until=MORNING + timedelta(days=1)
    )

    assert counted == pytest.approx(0.25)
    assert (written_at_once, writing) == (0.0, 1)
    assert written == pytest.approx(0.25)
    assert recorder.writing == 0


@run_async
async def test_a_record_the_store_refuses_is_logged_and_still_counted(
    caplog: pytest.LogCaptureFixture,
) -> None:
    usage = FailingUsage()
    budget = a_budget(started_at=MORNING - timedelta(days=1))
    recorder = UsageRecorder(usage=usage, budget=budget)

    with caplog.at_level(logging.ERROR):
        recorder.record(a_call(0.25))
        await recorder.close()

    assert await budget.spent_today() == pytest.approx(0.25)
    assert "the record of a call to claude-opus-5-5 could not be stored" in caplog.text


@run_async
async def test_each_call_is_logged_with_its_outcome_and_tokens_and_nothing_else(
    caplog: pytest.LogCaptureFixture,
) -> None:
    usage = InMemoryLlmUsageStore()
    recorder = UsageRecorder(usage=usage, budget=a_budget(usage))

    with caplog.at_level(logging.INFO):
        recorder.record(a_call(0.25))
        await recorder.close()

    (record,) = [r for r in caplog.records if getattr(r, "event", "") == "llm.call"]
    assert record.levelno == logging.INFO
    assert record.fields == {  # type: ignore[attr-defined]
        "provider": "anthropic",
        "model": "claude-opus-5-5",
        "effort": "medium",
        "outcome": "played",
        "cost_usd": 0.25,
        "duration_ms": 2100,
        "input_tokens": 300,
        "output_tokens": 100,
        "cache_read_tokens": 1300,
        "cache_write_tokens": 0,
    }


@run_async
async def test_a_dropped_call_is_logged_without_tokens(
    caplog: pytest.LogCaptureFixture,
) -> None:
    dropped = dataclasses.replace(a_call(0.5), tokens=None, latency_ms=None)
    usage = InMemoryLlmUsageStore()
    recorder = UsageRecorder(usage=usage, budget=a_budget(usage))

    with caplog.at_level(logging.INFO):
        recorder.record(dropped)
        await recorder.close()

    (record,) = [r for r in caplog.records if getattr(r, "event", "") == "llm.call"]
    assert record.fields["input_tokens"] is None  # type: ignore[attr-defined]
    assert record.fields["duration_ms"] is None  # type: ignore[attr-defined]


@run_async
async def test_closing_waits_for_the_records_written_meanwhile() -> None:
    usage = InMemoryLlmUsageStore()
    recorder = UsageRecorder(usage=usage, budget=a_budget(usage))

    recorder.record(a_call(0.1))
    await asyncio.sleep(0)
    recorder.record(a_call(0.2))
    await recorder.close()

    totals = await usage.totals(
        since=MORNING - timedelta(days=1), until=MORNING + timedelta(days=1)
    )
    assert [(total.model, total.calls) for total in totals] == [("claude-opus-5-5", 2)]
    assert totals[0].cost_usd == pytest.approx(0.3)
