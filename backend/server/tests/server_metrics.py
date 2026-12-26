"""Helpers for the metrics tests: read what ``/metrics`` or the adapter renders.

The tests import this module as ``server_metrics``. :func:`scraped` parses the
Prometheus text format with the client library's own parser, and :class:`Scrape`
answers the two questions a test asks of it: a sample's value, and how many series
there are.
"""

from dataclasses import dataclass
from typing import Final, Literal

from prometheus_client.parser import text_string_to_metric_families
from server_builders import NOW

from backgammon_server.application.llm_usage import CallOutcome, LlmUsage, TokenCounts
from backgammon_server.application.metrics import PoolSample, Sample, SocketKind


class RecordingMetrics:
    """A fake of the metrics port that writes each record down, in order, as a tuple.

    The first item is the method's name, and the rest what it was given.
    """

    def __init__(self) -> None:
        self.records: list[tuple[object, ...]] = []
        self.decision_seconds: list[float] = []

    def of(self, kind: str) -> list[tuple[object, ...]]:
        """Return the records of one method, without its name."""
        return [record[1:] for record in self.records if record[0] == kind]

    def request(
        self,
        *,
        method: str,
        route: str,
        status: int,
        seconds: float,  # noqa: ARG002 (a time is not a record)
    ) -> None:
        """Write the request down."""
        self.records.append(("request", method, route, status))

    def socket_opened(self, kind: SocketKind) -> None:
        """Write the socket down."""
        self.records.append(("socket_opened", kind))

    def socket_closed(self, kind: SocketKind, code: int) -> None:
        """Write the close down."""
        self.records.append(("socket_closed", kind, code))

    def command_applied(self, action: str, *, repeated: bool) -> None:
        """Write the command down."""
        self.records.append(("command_applied", action, repeated))

    def command_refused(self, error_code: str) -> None:
        """Write the refusal down."""
        self.records.append(("command_refused", error_code))

    def bot_decided(self, bot_id: str, seconds: float, *, fallback: str | None) -> None:
        """Write the decision down; its time goes to :attr:`decision_seconds`."""
        self.decision_seconds.append(seconds)
        self.records.append(("bot_decided", bot_id, fallback))

    def llm_call(self, usage: LlmUsage) -> None:
        """Write the call down."""
        self.records.append(("llm_call", usage))

    def exhibition_started(self, *, paid: bool) -> None:
        """Write the start down."""
        self.records.append(("exhibition_started", paid))

    def exhibition_finished(self) -> None:
        """Write the end down."""
        self.records.append(("exhibition_finished",))


GOOD_TOKEN: Final = "0123456789abcdef-scrape-token"  # noqa: S105 (a test's token)
"""A token of the length the settings accept."""


@dataclass(frozen=True, slots=True)
class Series:
    """One sample of a scrape: a name, its labels and its value."""

    name: str
    labels: tuple[tuple[str, str], ...]
    value: float


class Scrape:
    """The samples of one scrape of the metrics.

    :param text: The Prometheus text format, as the endpoint serves it.
    """

    def __init__(self, text: str) -> None:
        self.text = text
        self.series = [
            Series(sample.name, tuple(sorted(sample.labels.items())), sample.value)
            for family in text_string_to_metric_families(text)
            for sample in family.samples
        ]

    def names(self) -> set[str]:
        """Every sample name there is."""
        return {series.name for series in self.series}

    def value(self, name: str, **labels: str) -> float | None:
        """Return the value of the sample with these labels, or ``None`` if none has."""
        wanted = tuple(sorted(labels.items()))
        for series in self.series:
            if series.name == name and series.labels == wanted:
                return series.value
        return None

    def number(self, name: str, **labels: str) -> float:
        """Return the value of the sample with these labels; it must exist."""
        found = self.value(name, **labels)
        assert found is not None, f"no sample {name} with {labels}"
        return found

    def labels_of(self, name: str, label: str) -> set[str]:
        """Return the values one label takes in the samples called ``name``."""
        return {
            value
            for series in self.series
            if series.name == name
            for key, value in series.labels
            if key == label
        }

    def count(self, prefix: str = "backgammon_") -> int:
        """Return how many series the metrics of this project have."""
        return sum(series.name.startswith(prefix) for series in self.series)


def scraped(text: str | bytes) -> Scrape:
    """Parse the text of a scrape."""
    return Scrape(text.decode() if isinstance(text, bytes) else text)


TOKENS: Final = TokenCounts(input=100, output=20, cache_write=5, cache_read=300)
"""The tokens of a call that read a lot from the cache."""

GUESTS: Final = PoolSample(kind="guests", workers=4, busy=3, queued=2)
ARENA: Final = PoolSample(kind="arena", workers=2, busy=0, queued=0)


def a_sample(  # noqa: PLR0913 (the levels of a server, all keyword-only)
    *,
    storage: Literal["memory", "postgresql"] = "postgresql",
    database_up: bool = True,
    sessions: int = 3,
    exhibitions: int = 1,
    pools: tuple[PoolSample, ...] = (GUESTS, ARENA),
    llm_budget_usd: float = 100.0,
    llm_spent_usd: float | None = 25.0,
) -> Sample:
    """Return the levels of a healthy server, with the given ones replaced."""
    return Sample(
        storage=storage,
        database_up=database_up,
        sessions=sessions,
        exhibitions=exhibitions,
        pools=pools,
        llm_budget_usd=llm_budget_usd,
        llm_spent_usd=llm_spent_usd,
    )


def a_call(
    *,
    model: str = "claude-haiku-5-5",
    outcome: CallOutcome = "played",
    tokens: TokenCounts | None = TOKENS,
    cost: float = 0.01,
) -> LlmUsage:
    """Return a paid call's record."""
    return LlmUsage(
        recorded_at=NOW,
        provider="anthropic",
        model=model,
        cost_usd=cost,
        outcome=outcome,
        tokens=tokens,
        latency_ms=1200,
    )
