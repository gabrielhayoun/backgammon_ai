"""The operator's use cases for paid models: the kill switch, the spend, the clean-up.

The operator is whoever runs the server (ADR-010): these use cases take no principal,
and the composition root wires them into the server's command line, ``backgammon-bots
llm``, and into no route (BG-65).

- :class:`SetLlmSwitch`: turn every paid model off, or on again; the server reads the
  switch within a few seconds;
- :class:`ReadLlmStatus`: the switch, and what the calls of the UTC day have cost, per
  model (:class:`LlmStatus`);
- :class:`CleanUpLlmUsage`: remove the records older than the retention (PRD DATA-09).
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from backgammon_server.application.llm_guards import day_of, switch_value
from backgammon_server.application.llm_usage import (
    LLM_KILL_SWITCH,
    OperatorSetting,
    UsageTotal,
)
from backgammon_server.application.ports import (
    Clock,
    LlmUsageStore,
    OperatorSettingsStore,
)

__all__ = ["CleanUpLlmUsage", "LlmStatus", "ReadLlmStatus", "SetLlmSwitch"]


class SetLlmSwitch:
    """Turn every paid model off, or on again, with the operator's kill switch.

    :param settings: The operator's settings.
    :param clock: Gives the time the switch is set at.
    """

    __slots__ = ("_clock", "_settings")

    def __init__(self, *, settings: OperatorSettingsStore, clock: Clock) -> None:
        """Keep the store and the clock."""
        self._settings = settings
        self._clock = clock

    async def execute(self, *, on: bool) -> OperatorSetting:
        """Set the switch.

        :param on: ``True`` turns the switch on, so no paid model plays; ``False`` turns
            it off again.
        :return: The setting as stored.
        """
        setting = OperatorSetting(
            key=LLM_KILL_SWITCH,
            value=switch_value(on=on),
            updated_at=self._clock.now(),
        )
        await self._settings.put(setting)
        return setting


@dataclass(frozen=True, slots=True, kw_only=True)
class LlmStatus:
    """The paid models as the operator sees them: the switch, and the day's calls.

    :param switch: The kill switch as the operator last set it; ``None`` when it was
        never set, and the server goes by ``BG_CLAUDE_KILL_SWITCH``.
    :param day: The UTC day the totals are for.
    :param totals: The day's calls and their cost, per model.
    """

    switch: OperatorSetting | None
    day: date
    totals: tuple[UsageTotal, ...]

    @property
    def spent_usd(self) -> float:
        """What the day's calls cost, in US dollars."""
        return sum(total.cost_usd for total in self.totals)


class ReadLlmStatus:
    """Read the kill switch and what the calls of the current UTC day have cost.

    :param settings: The operator's settings.
    :param usage: The record of the calls.
    :param clock: Tells the day.
    """

    __slots__ = ("_clock", "_settings", "_usage")

    def __init__(
        self, *, settings: OperatorSettingsStore, usage: LlmUsageStore, clock: Clock
    ) -> None:
        """Keep the stores and the clock."""
        self._settings = settings
        self._usage = usage
        self._clock = clock

    async def execute(self) -> LlmStatus:
        """Return the switch, and the day's calls per model."""
        today = day_of(self._clock.now())
        start = datetime.combine(today, time(), tzinfo=UTC)
        return LlmStatus(
            switch=await self._settings.get(LLM_KILL_SWITCH),
            day=today,
            totals=await self._usage.totals(
                since=start, until=start + timedelta(days=1)
            ),
        )


class CleanUpLlmUsage:
    """Remove the records of the paid calls older than the retention.

    :param usage: The record of the calls.
    :param clock: Gives the time the retention counts back from.
    :param retention: How long a record is kept.
    :raises ValueError: If the retention is not positive.
    """

    __slots__ = ("_clock", "_retention", "_usage")

    def __init__(
        self, *, usage: LlmUsageStore, clock: Clock, retention: timedelta
    ) -> None:
        """Keep the store, the clock and the retention."""
        if retention <= timedelta(0):
            msg = f"a retention is a positive time, not {retention}"
            raise ValueError(msg)
        self._usage = usage
        self._clock = clock
        self._retention = retention

    async def execute(self) -> int:
        """Remove the records of the calls that ended before the retention began.

        :return: How many were removed.
        """
        return await self._usage.remove_before(self._clock.now() - self._retention)
