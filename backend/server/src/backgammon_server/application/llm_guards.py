"""The operator's guards on paid model calls, and the record of each call (BG-65).

Every call to a paid model costs the operator money, whichever guest caused it, and with
no accounts there is no one to bill a quota to (ADR-010, ADR-014). Two global guards
bound the bill, for every provider at once:

- :class:`KillSwitch`: the operator's emergency brake, read live from the store
  (:data:`~backgammon_server.application.llm_usage.LLM_KILL_SWITCH`), at most
  :data:`SWITCH_REFRESH` old, with the environment's value until the operator sets it;
- :class:`DailyBudget`: a cap in US dollars on what the calls of a UTC day cost. A call
  starts only if the day's spend, the bounds of the calls in flight and its own bound
  stay within the cap, so the cap is never passed: each call holds a
  :class:`Reservation` of its bound until it ends.

:class:`LlmGuard` asks both, and says why it refuses. Reading the store is async and
the agents' gate before a call is not (BG-82's ``before_call``), so a seat first
refreshes the guard (:meth:`LlmGuard.refresh`), then the gate asks it at once
(:meth:`LlmGuard.permit`). A store that fails never stalls a seat: the switch keeps its
last value, and the budget refuses until the day's spend can be read again.

:class:`UsageRecorder` records each call: in the day's spend at once, and in the store
off the decision's path, in a task of its own. When a seat falls back for a whole match,
it tells a :data:`NoticeSink` once, with a :class:`FallbackNotice` (BG-66 shows it).
"""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Final, Literal

from backgammon_server.application.ids import MatchId, UserId
from backgammon_server.application.llm_usage import LLM_KILL_SWITCH, LlmUsage
from backgammon_server.application.logs import event
from backgammon_server.application.metrics import NO_METRICS, Metrics
from backgammon_server.application.ports import (
    Clock,
    LlmUsageStore,
    OperatorSettingsStore,
)

__all__ = [
    "SWITCH_REFRESH",
    "DailyBudget",
    "FallbackNotice",
    "GuardRefusal",
    "KillSwitch",
    "LlmGuard",
    "NoticeReason",
    "NoticeSink",
    "Reservation",
    "UsageRecorder",
    "day_of",
    "switch_value",
]

_LOGGER: Final = logging.getLogger(__name__)

SWITCH_REFRESH: Final = timedelta(seconds=5)
"""How long the server trusts the kill switch it read before it reads it again."""

_ON: Final = "true"
_OFF: Final = "false"
"""The values the kill switch is stored with."""

type GuardRefusal = Literal["switched_off", "budget_spent"]
"""Why the guard refuses a call: the kill switch is on, or the day's budget would be
passed."""

type NoticeReason = Literal["switched_off", "budget_spent", "not_configured"]
"""Why a seat falls back for a whole match: a guard refuses, or the model cannot be
called at all on this server (no key, or no ``llm`` extra)."""


def day_of(moment: datetime) -> date:
    """Return the UTC day ``moment`` falls on: the budget's day.

    :param moment: An aware instant.

    >>> from datetime import timezone
    >>> day_of(datetime(2026, 12, 25, 23, 30, tzinfo=timezone(timedelta(hours=-2))))
    datetime.date(2026, 12, 26)
    """
    return moment.astimezone(UTC).date()


def switch_value(*, on: bool) -> str:
    """Return the text the kill switch is stored as.

    :param on: Whether the switch is on, which turns every paid model off.

    >>> switch_value(on=True)
    'true'
    """
    return _ON if on else _OFF


class KillSwitch:
    """The operator's switch that turns every paid model off, read live from the store.

    The value is read again once :data:`SWITCH_REFRESH` has passed, so the operator's
    command reaches the server within a few seconds. Until the operator sets it, the
    switch has its initial value, ``BG_CLAUDE_KILL_SWITCH``'s. A value that is neither
    ``true`` nor ``false`` turns the switch on, and is logged.

    :param settings: The operator's settings.
    :param clock: The clock that tells when the value is stale.
    :param initial: The value until the operator sets one.
    :param refresh: How long a value read is trusted.
    """

    __slots__ = ("_checked_at", "_clock", "_initial", "_on", "_refresh", "_settings")

    def __init__(
        self,
        *,
        settings: OperatorSettingsStore,
        clock: Clock,
        initial: bool,
        refresh: timedelta = SWITCH_REFRESH,
    ) -> None:
        """Start with the initial value, not read from the store yet."""
        self._settings = settings
        self._clock = clock
        self._initial = initial
        self._on = initial
        self._refresh = refresh
        self._checked_at: datetime | None = None

    @property
    def on(self) -> bool:
        """Whether the switch was on when last read: what :meth:`is_on` last said."""
        return self._on

    async def is_on(self) -> bool:
        """Return whether the switch is on, reading the store when the value is stale.

        A store that cannot be read leaves the last value, and is logged.
        """
        now = self._clock.now()
        checked = self._checked_at
        if checked is not None and now - checked < self._refresh:
            return self._on
        self._checked_at = now
        try:
            setting = await self._settings.get(LLM_KILL_SWITCH)
        except Exception:  # any store failure: the switch keeps its last value
            _LOGGER.exception(
                "the kill switch cannot be read; it stays %s",
                "on" if self._on else "off",
                extra=event("llm.switch_unreadable"),
            )
            return self._on
        if setting is None:
            self._on = self._initial
        elif setting.value in (_ON, _OFF):
            self._on = setting.value == _ON
        else:
            _LOGGER.warning(
                "the kill switch holds %r, neither true nor false: it counts as on",
                setting.value,
                extra=event("llm.switch_invalid"),
            )
            self._on = True
        return self._on


class Reservation:
    """A call's bound, held against the day's budget while the call is in flight.

    :param amount: The most the call can cost, in US dollars.
    """

    __slots__ = ("amount",)

    def __init__(self, amount: float) -> None:
        """Keep the amount."""
        self.amount = amount


class DailyBudget:
    """The operator's cap on what the paid calls of a UTC day cost, in US dollars.

    The server runs as one process (ADR-005), which keeps the tally: what the calls
    recorded before it started cost is read from the store once a day, and every call it
    records is added at once (:meth:`add`), before its record is written. A call in
    flight holds a :class:`Reservation` of its bound until it ends.

    :param usage: The record of the calls.
    :param clock: The clock that tells the day.
    :param limit_usd: The cap; 0 lets no call start.
    :param started_at: When the process started: the store's records before it are read,
        and the later ones are the process's own; the clock's time by default.
    :raises ValueError: If the cap is negative or not a number.
    """

    __slots__ = (
        "_before",
        "_clock",
        "_day",
        "_limit",
        "_mine",
        "_reservations",
        "_started_at",
        "_usage",
    )

    def __init__(
        self,
        *,
        usage: LlmUsageStore,
        clock: Clock,
        limit_usd: float,
        started_at: datetime | None = None,
    ) -> None:
        """Keep the cap; the day's spend is read when first asked."""
        if not limit_usd >= 0:
            msg = f"a daily budget is zero or more US dollars, not {limit_usd}"
            raise ValueError(msg)
        self._usage = usage
        self._clock = clock
        self._limit = limit_usd
        self._started_at = clock.now() if started_at is None else started_at
        self._day: date | None = None
        self._before = 0.0
        self._mine: dict[date, float] = {}
        self._reservations: set[Reservation] = set()

    @property
    def limit_usd(self) -> float:
        """The cap, in US dollars a UTC day."""
        return self._limit

    @property
    def reserved_usd(self) -> float:
        """The bounds the calls in flight hold, in US dollars."""
        return sum(reservation.amount for reservation in self._reservations)

    async def spent_today(self) -> float:
        """Return what the calls of the current UTC day have cost so far.

        The store is read once a day, at the day's first call.

        :raises Exception: Whatever the store raises when the day's first read fails;
            the next call reads again.
        """
        today = day_of(self._clock.now())
        if self._day != today:
            start = datetime.combine(today, time(), tzinfo=UTC)
            until = min(start + timedelta(days=1), self._started_at)
            before = (
                await self._usage.spent(since=start, until=until)
                if start < until
                else 0.0
            )
            self._day, self._before = today, before
            self._mine = {day: cost for day, cost in self._mine.items() if day >= today}
        return self._before + self._mine.get(today, 0.0)

    async def allows(self, bound_usd: float) -> bool:
        """Return whether a call that costs at most ``bound_usd`` may start now.

        :param bound_usd: The most the call can cost.
        """
        spent = await self.spent_today()
        return spent + self.reserved_usd + bound_usd <= self._limit

    def reserve(self, bound_usd: float) -> Reservation | None:
        """Hold ``bound_usd`` for a call about to start, if the cap allows it.

        It reads nothing: the day's spend must have been read today
        (:meth:`spent_today`), or the call is refused.

        :param bound_usd: The most the call can cost.
        :return: The reservation, to :meth:`release` when the call ends; ``None`` when
            the call would take the day past the cap, or the day's spend is not known.
        """
        today = day_of(self._clock.now())
        if self._day != today:
            return None
        spent = self._before + self._mine.get(today, 0.0)
        if spent + self.reserved_usd + bound_usd > self._limit:
            return None
        reservation = Reservation(bound_usd)
        self._reservations.add(reservation)
        return reservation

    def release(self, reservation: Reservation) -> None:
        """Give a reservation back, once its call has ended; again does nothing.

        :param reservation: What :meth:`reserve` returned.
        """
        self._reservations.discard(reservation)

    def add(self, usage: LlmUsage) -> None:
        """Count a call's cost in the day it ended.

        :param usage: The call's record.
        """
        day = day_of(usage.recorded_at)
        self._mine[day] = self._mine.get(day, 0.0) + usage.cost_usd


class LlmGuard:
    """Whether a paid model may be called now: the switch is off and the budget allows.

    One switch and one budget guard every provider (the owner's cap is a limit of the
    day, whoever serves the call). A provider the operator has turned off on its own,
    as ``BG_OPENAI_KILL_SWITCH`` does, has a guard of its own over the same switch and
    budget (:meth:`for_provider`), which refuses with ``switched_off`` whatever they
    say.

    :param switch: The operator's kill switch.
    :param budget: The day's budget.
    :param off: Whether this guard's provider is turned off on its own.
    """

    __slots__ = ("_off", "budget", "switch")

    def __init__(
        self, *, switch: KillSwitch, budget: DailyBudget, off: bool = False
    ) -> None:
        """Keep the switch, the budget and whether the provider is off."""
        self.switch = switch
        self.budget = budget
        self._off = off

    def for_provider(self, *, off: bool) -> "LlmGuard":
        """Return the guard of one provider: this one's switch and budget, shared.

        :param off: Whether the provider is turned off on its own.
        """
        return LlmGuard(switch=self.switch, budget=self.budget, off=off)

    async def refusal(self, bound_usd: float) -> GuardRefusal | None:
        """Return why a call that costs at most ``bound_usd`` may not start, if so.

        A day's spend that cannot be read refuses the call, and is logged: the budget
        fails closed.

        :param bound_usd: The most the call can cost.
        :return: ``None`` when it may start.
        """
        if await self.switch.is_on() or self._off:
            return "switched_off"
        try:
            allowed = await self.budget.allows(bound_usd)
        except Exception:  # any store failure: no call starts until the spend is known
            _LOGGER.exception(
                "the day's spend cannot be read; no paid call starts",
                extra=event("llm.spend_unreadable"),
            )
            return "budget_spent"
        return None if allowed else "budget_spent"

    async def refresh(self) -> None:
        """Read the switch if it is stale, and the day's spend if the day is new.

        A spend that cannot be read is logged, and :meth:`permit` then refuses.
        """
        await self.switch.is_on()
        try:
            await self.budget.spent_today()
        except Exception:  # any store failure: no call starts until the spend is known
            _LOGGER.exception(
                "the day's spend cannot be read; no paid call starts",
                extra=event("llm.spend_unreadable"),
            )

    def permit(self, bound_usd: float) -> Reservation | GuardRefusal:
        """Let a call start now, holding its bound, or say why it may not.

        It reads nothing: it goes by the switch and the spend :meth:`refresh` read.

        :param bound_usd: The most the call can cost.
        :return: The reservation to give back with :meth:`release` when the call ends,
            or the refusal.
        """
        if self.switch.on or self._off:
            return "switched_off"
        reservation = self.budget.reserve(bound_usd)
        return "budget_spent" if reservation is None else reservation

    def release(self, reservation: Reservation) -> None:
        """Give a call's reservation back, once the call has ended; again does nothing.

        :param reservation: What :meth:`permit` returned.
        """
        self.budget.release(reservation)


@dataclass(frozen=True, slots=True, kw_only=True)
class FallbackNotice:
    """A seat's bot stops calling its model for now: another bot plays its moves.

    :param match_id: The match; ``None`` outside a match.
    :param bot_id: The seat's bot.
    :param reason: Why.
    """

    match_id: MatchId | None
    bot_id: UserId
    reason: NoticeReason


type NoticeSink = Callable[[FallbackNotice], None]
"""Takes a seat's notice: the composition root logs it, and BG-66 shows it."""


class UsageRecorder:
    """Records each paid call: in the day's spend at once, in the store off the path.

    The record is written by a task of its own, so the decision never waits for the
    store; a write that fails is logged, and the day's spend still counts the call.

    :param usage: The record of the calls.
    :param budget: The day's budget, which counts each call.
    :param metrics: Counts each call, its tokens and its cost (BG-74).
    """

    __slots__ = ("_budget", "_metrics", "_tasks", "_usage")

    def __init__(
        self,
        *,
        usage: LlmUsageStore,
        budget: DailyBudget,
        metrics: Metrics = NO_METRICS,
    ) -> None:
        """Keep the store and the budget; nothing is being written yet."""
        self._usage = usage
        self._budget = budget
        self._metrics = metrics
        self._tasks: set[asyncio.Task[None]] = set()

    @property
    def writing(self) -> int:
        """How many records are being written."""
        return len(self._tasks)

    def record(self, usage: LlmUsage) -> None:
        """Count the call in the day's spend, and write its record in the background.

        Call it from the event loop, as an agent's callback does.

        :param usage: The call's record.
        """
        self._budget.add(usage)
        self._metrics.llm_call(usage)
        _log_call(usage)
        task = asyncio.get_running_loop().create_task(
            self._write(usage), name=f"usage record of {usage.model}"
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def close(self) -> None:
        """Wait until every record being written is written, or has failed.

        A record recorded meanwhile is waited for too.
        """
        while self._tasks:
            writing = tuple(self._tasks)
            await asyncio.gather(*writing)
            self._tasks.difference_update(writing)

    async def _write(self, usage: LlmUsage) -> None:
        """Write one record; log, and go on, if the store refuses it."""
        try:
            await self._usage.add(usage)
        except Exception:  # a lost record must not stop the game; the spend counts it
            _LOGGER.exception(
                "the record of a call to %s could not be stored; the day's spend "
                "still counts its cost",
                usage.model,
                extra=event(
                    "llm.record_failed", provider=usage.provider, model=usage.model
                ),
            )


def _log_call(usage: LlmUsage) -> None:
    """Say how a paid call ended and what it used: never its prompt, answer or key."""
    tokens = usage.tokens
    _LOGGER.info(
        "a call to %s ended: %s, $%.4f",
        usage.model,
        usage.outcome,
        usage.cost_usd,
        extra=event(
            "llm.call",
            provider=usage.provider,
            model=usage.model,
            effort=usage.effort,
            outcome=usage.outcome,
            cost_usd=round(usage.cost_usd, 6),
            duration_ms=usage.latency_ms,
            input_tokens=None if tokens is None else tokens.input,
            output_tokens=None if tokens is None else tokens.output,
            cache_read_tokens=None if tokens is None else tokens.cache_read,
            cache_write_tokens=None if tokens is None else tokens.cache_write,
        ),
    )
