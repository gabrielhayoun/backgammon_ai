"""The metrics port's Prometheus adapter, over ``prometheus-client`` (BG-74, ADR-018).

:class:`PrometheusMetrics` implements both halves of the application's port
(:mod:`backgammon_server.application.metrics`): it records what the server does into
counters, gauges and histograms of a registry of its own, and it serves them in the
Prometheus text format. This is the only module that imports the library.

What happens is recorded as it happens. What is a level is read when the metrics are
scraped: :meth:`PrometheusMetrics.render` awaits the sampler the composition root gave
it, and one collector turns the :class:`~backgammon_server.application.metrics.Sample`
into gauges, leaving out a reading that failed rather than serving a stale one.

Cardinality is bounded here, not by each caller (ADR-018, decision 9): the method, the
status, the close code, the bot, the model and the fallback reason are values that a
client or a provider could choose, so a value outside the known set is counted as
``other`` (``external`` for a bot that is not in the catalogue). The route is a template
the code writes, and the actions, error codes and outcomes are closed unions, so the
series of a server never grow with its matches, guests or requests.
"""

import logging
import re
from collections.abc import Iterable, Iterator
from typing import Final

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from prometheus_client.core import GaugeMetricFamily, Metric
from prometheus_client.gc_collector import GCCollector
from prometheus_client.platform_collector import PlatformCollector
from prometheus_client.process_collector import ProcessCollector
from prometheus_client.registry import Collector

from backgammon_server.application.llm_usage import LlmUsage
from backgammon_server.application.logs import event
from backgammon_server.application.metrics import (
    FALLBACK_REASONS,
    Sample,
    Sampler,
    SocketKind,
)

__all__ = ["PROCESS_SAMPLE_NAMES", "PrometheusMetrics"]

_LOGGER: Final = logging.getLogger(__name__)

OTHER: Final = "other"
"""The label value of anything outside a known set."""

EXTERNAL: Final = "external"
"""The label value of every bot that is not in the catalogue."""

_STATIC: Final = "static"
"""The route label of what the single-page app serves, whose mount has no template."""

_METHODS: Final = frozenset(
    {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}
)
"""The methods that count by name; a client may send any other word."""

_CLOSE_CODES: Final = frozenset(
    {1000, 1001, 1005, 1006, 1009, 1011, 1012, 1013, 4401, 4403, 4404, 4426, 4429}
)
"""The close codes that count by number: the ones the server sends (``CloseCode``) and
the ones WebSocket registers for a client that leaves; a client may close with any
other number."""

_SNAPSHOT: Final = re.compile(r"-(?:\d{4}-\d{2}-\d{2}|\d{8})$")
"""The date a provider appends to a model's id to name a snapshot of it."""

_FIRST_STATUS: Final = 100
_LAST_STATUS: Final = 599

_REQUEST_BUCKETS: Final = (
    0.005,
    0.01,
    0.025,
    0.05,
    0.1,
    0.25,
    0.5,
    1.0,
    2.5,
    5.0,
    10.0,
    30.0,
)
"""Seconds: a request is quick, and a bot's long poll waits up to half a minute."""

_DECISION_BUCKETS: Final = (
    0.001,
    0.005,
    0.025,
    0.1,
    0.25,
    0.5,
    1.0,
    2.5,
    5.0,
    10.0,
    20.0,
    45.0,
    60.0,
)
"""Seconds: a heuristic bot decides in milliseconds, the TD search is bounded by 5 (the
pool's deadline) and a paid model by 45 (the call's deadline)."""

PROCESS_SAMPLE_NAMES: Final = frozenset(
    {
        "process_virtual_memory_bytes",
        "process_resident_memory_bytes",
        "process_start_time_seconds",
        "process_cpu_seconds_total",
        "process_open_fds",
        "process_max_fds",
    }
)
"""What the library's process collector serves on Linux. It reads ``/proc``, so it
serves nothing elsewhere; the names are listed for the files that refer to them."""

_TOKEN_KINDS: Final = ("input", "output", "cache_read", "cache_write")


class _Levels(Collector):
    """The gauges of the levels read at a scrape, from the last :class:`Sample`."""

    def __init__(self) -> None:
        self.sample: Sample | None = None

    def collect(self) -> Iterator[Metric]:
        """Yield every level family; a family without a reading has no sample."""
        sample = self.sample
        database = GaugeMetricFamily(
            "backgammon_database_up",
            "1 when the database answers the health check's probe, else 0.",
            labels=["storage"],
        )
        sessions = GaugeMetricFamily(
            "backgammon_match_sessions_active", "Match sessions that are live."
        )
        running = GaugeMetricFamily(
            "backgammon_arena_exhibitions_running",
            "Exhibitions in progress in this process.",
        )
        workers = GaugeMetricFamily(
            "backgammon_pool_workers",
            "Worker processes of a pool of bots.",
            labels=["kind"],
        )
        busy = GaugeMetricFamily(
            "backgammon_pool_busy_workers",
            "Workers of a pool that run a decision.",
            labels=["kind"],
        )
        queued = GaugeMetricFamily(
            "backgammon_pool_queued_decisions",
            "Decisions of a pool that wait for a worker.",
            labels=["kind"],
        )
        budget = GaugeMetricFamily(
            "backgammon_llm_budget_usd",
            "The day's cap on the cost of paid model calls, in US dollars.",
        )
        spent = GaugeMetricFamily(
            "backgammon_llm_spent_today_usd",
            "What the paid model calls of the UTC day have cost so far, in US dollars.",
        )
        used = GaugeMetricFamily(
            "backgammon_llm_budget_used_ratio",
            "The day's spend over its cap; 0 when the cap is 0 (paid models off).",
        )
        if sample is not None:
            database.add_metric([sample.storage], float(sample.database_up))
            sessions.add_metric([], float(sample.sessions))
            running.add_metric([], float(sample.exhibitions))
            for pool in sample.pools:
                workers.add_metric([pool.kind], float(pool.workers))
                busy.add_metric([pool.kind], float(pool.busy))
                queued.add_metric([pool.kind], float(pool.queued))
            budget.add_metric([], sample.llm_budget_usd)
            if sample.llm_spent_usd is not None:
                spent.add_metric([], sample.llm_spent_usd)
                ratio = (
                    sample.llm_spent_usd / sample.llm_budget_usd
                    if sample.llm_budget_usd > 0
                    else 0.0
                )
                used.add_metric([], ratio)
        yield from (database, sessions, running, workers, busy, queued)
        yield from (budget, spent, used)


class PrometheusMetrics:
    """The server's metrics, recorded and served in the Prometheus text format.

    Every instance has a registry of its own, so two apps in one process share nothing.

    :param bots: The ids of the built-in bots of the catalogue: the only values of a
        ``bot_id`` label; any other bot is ``external``.
    :param models: The paid models that have a price: the only values of a ``model``
        label, a snapshot counted as its model; any other is ``other``.
    :param sampler: Reads the levels at each scrape; none serves events only.
    """

    def __init__(
        self,
        *,
        bots: Iterable[str] = (),
        models: Iterable[str] = (),
        sampler: Sampler | None = None,
    ) -> None:
        """Register the families; nothing is recorded yet."""
        self._bots = frozenset(bots)
        self._models = frozenset(models)
        self._sampler = sampler
        self._levels = _Levels()
        registry = CollectorRegistry()
        self._registry = registry
        self._requests = Counter(
            "backgammon_http_requests",
            "HTTP requests, by method, route template and status.",
            ["method", "route", "status"],
            registry=registry,
        )
        self._request_seconds = Histogram(
            "backgammon_http_request_duration_seconds",
            "How long an HTTP request took, by method and route template.",
            ["method", "route"],
            buckets=_REQUEST_BUCKETS,
            registry=registry,
        )
        self._sockets = Gauge(
            "backgammon_sockets_open",
            "WebSockets that are open: players', watchers' and bots'.",
            ["kind"],
            registry=registry,
        )
        for kind in ("player", "watcher", "bot"):
            self._sockets.labels(kind).set(0)
        self._socket_closes = Counter(
            "backgammon_socket_closes",
            "WebSockets that closed, by kind and close code.",
            ["kind", "code"],
            registry=registry,
        )
        self._commands = Counter(
            "backgammon_commands",
            "Commands carried out, by action; a repeated one changed nothing.",
            ["action", "outcome"],
            registry=registry,
        )
        self._refused = Counter(
            "backgammon_commands_refused",
            "Commands refused, by the wire's error code.",
            ["error_code"],
            registry=registry,
        )
        self._decisions = Histogram(
            "backgammon_bot_decision_seconds",
            "How long a built-in bot's agent took to decide, an exhibition's pace "
            "excluded.",
            ["bot_id"],
            buckets=_DECISION_BUCKETS,
            registry=registry,
        )
        self._fallbacks = Counter(
            "backgammon_bot_fallbacks",
            "Decisions that a fallback made instead of the bot, by reason.",
            ["bot_id", "reason"],
            registry=registry,
        )
        self._exhibitions_started = Counter(
            "backgammon_arena_exhibitions_started",
            "Exhibitions started, by whether a paid model plays in them.",
            ["paid"],
            registry=registry,
        )
        self._exhibitions_finished = Counter(
            "backgammon_arena_exhibitions_finished",
            "Exhibitions that ended.",
            registry=registry,
        )
        self._llm_calls = Counter(
            "backgammon_llm_calls",
            "Paid model calls, by provider, model and how they ended.",
            ["provider", "model", "outcome"],
            registry=registry,
        )
        self._llm_tokens = Counter(
            "backgammon_llm_tokens",
            "Tokens the paid model calls were billed for, by kind.",
            ["provider", "model", "kind"],
            registry=registry,
        )
        self._llm_cost = Counter(
            "backgammon_llm_cost_usd",
            "What the paid model calls cost at list price, in US dollars.",
            ["provider", "model"],
            registry=registry,
        )
        registry.register(self._levels)
        ProcessCollector(registry=registry)
        PlatformCollector(registry=registry)
        GCCollector(registry=registry)

    @property
    def content_type(self) -> str:
        """The ``Content-Type`` of the text format."""
        return CONTENT_TYPE_LATEST

    def sample_with(self, sampler: Sampler) -> None:
        """Read the levels with ``sampler`` from the next scrape on.

        The composition root calls it once the pools, the sessions and the database that
        the sampler reads exist.
        """
        self._sampler = sampler

    async def render(self) -> bytes:
        """Read the levels, and return every metric in the text format.

        A sampler that fails is logged, and the events and the process are served
        without levels: a scrape that fails would hide everything else too.
        """
        self._levels.sample = await self._read_levels()
        return generate_latest(self._registry)

    def sample_names(self) -> frozenset[str]:
        """Return the name of every sample this registry can serve, none recorded yet.

        A counter's ``_total``, a histogram's ``_bucket``, ``_sum`` and ``_count``, a
        gauge's own name, and the process collector's: what a dashboard or a rule may
        refer to.
        """
        names: set[str] = set(PROCESS_SAMPLE_NAMES)
        for family in self._registry.collect():
            match family.type:
                case "counter":
                    names |= {f"{family.name}_total", f"{family.name}_created"}
                case "histogram":
                    names |= {
                        f"{family.name}_{suffix}"
                        for suffix in ("bucket", "sum", "count", "created")
                    }
                case _:
                    names.add(family.name)
        return frozenset(names)

    # ------------------------------------------------------------------ the port

    def request(self, *, method: str, route: str, status: int, seconds: float) -> None:
        """Record a finished HTTP request."""
        verb = method if method in _METHODS else OTHER
        template = route or _STATIC
        code = str(status) if _FIRST_STATUS <= status <= _LAST_STATUS else "0"
        self._requests.labels(verb, template, code).inc()
        self._request_seconds.labels(verb, template).observe(seconds)

    def socket_opened(self, kind: SocketKind) -> None:
        """Record a socket that opened."""
        self._sockets.labels(kind).inc()

    def socket_closed(self, kind: SocketKind, code: int) -> None:
        """Record a socket that closed, with the code it closed with."""
        self._sockets.labels(kind).dec()
        self._socket_closes.labels(
            kind, str(code) if code in _CLOSE_CODES else OTHER
        ).inc()

    def command_applied(self, action: str, *, repeated: bool) -> None:
        """Record a command carried out, or answered as the repeat of one that was."""
        self._commands.labels(action, "repeated" if repeated else "applied").inc()

    def command_refused(self, error_code: str) -> None:
        """Record a command refused, with the wire's error code."""
        self._refused.labels(error_code).inc()

    def bot_decided(self, bot_id: str, seconds: float, *, fallback: str | None) -> None:
        """Record a decision of a built-in bot."""
        bot = bot_id if bot_id in self._bots else EXTERNAL
        self._decisions.labels(bot).observe(seconds)
        if fallback is not None:
            reason = fallback if fallback in FALLBACK_REASONS else OTHER
            self._fallbacks.labels(bot, reason).inc()

    def llm_call(self, usage: LlmUsage) -> None:
        """Record a paid model's call: its outcome, its tokens and its cost."""
        provider, model = usage.provider, self._model(usage.model)
        self._llm_calls.labels(provider, model, usage.outcome).inc()
        self._llm_cost.labels(provider, model).inc(usage.cost_usd)
        if usage.tokens is not None:
            counts = {
                "input": usage.tokens.input,
                "output": usage.tokens.output,
                "cache_read": usage.tokens.cache_read,
                "cache_write": usage.tokens.cache_write,
            }
            for kind in _TOKEN_KINDS:
                self._llm_tokens.labels(provider, model, kind).inc(counts[kind])

    def exhibition_started(self, *, paid: bool) -> None:
        """Record an exhibition that started."""
        self._exhibitions_started.labels("true" if paid else "false").inc()

    def exhibition_finished(self) -> None:
        """Record an exhibition that ended."""
        self._exhibitions_finished.inc()

    # ----------------------------------------------------------------- internals

    def _model(self, model: str) -> str:
        """Return a model's label: itself, its snapshot's model, or ``other``."""
        if model in self._models:
            return model
        base = _SNAPSHOT.sub("", model)
        return base if base in self._models else OTHER

    async def _read_levels(self) -> Sample | None:
        """Return the levels now; ``None`` when there is no sampler or it failed."""
        if self._sampler is None:
            return None
        try:
            return await self._sampler()
        except (
            Exception
        ) as error:  # the boundary: a failed reading must not hide the rest
            _LOGGER.warning(
                "the metrics' levels could not be read, and are left out: %s",
                type(error).__name__,
                exc_info=error,
                extra=event("metrics.sample_failed"),
            )
            return None
