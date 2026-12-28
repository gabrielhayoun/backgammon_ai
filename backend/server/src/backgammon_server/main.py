"""The composition root: the only module that knows every layer (ADR-002).

:func:`build_application` builds the server by hand (Y103): the adapters of
:mod:`backgammon_server.infrastructure` first, then the use cases of
:mod:`backgammon_server.application`, each given the ports it needs. The store is the
PostgreSQL database that ``BG_DATABASE_URL`` names (:func:`database_for`), or, without
it, in development, an in-memory database that loses everything when the server stops
(production refuses to start without one, BG-37); events go through one in-process
event bus. Importing this module builds nothing.

:func:`create_app` is what uvicorn serves (``uvicorn backgammon_server.main:create_app
--factory``): it reads the ``BG_`` settings, builds the server over the store they
name, and puts the REST API of :mod:`backgammon_server.api` over its use cases, with
the matches' live channels, which listen to the buses, and a health check that asks the
database whether it answers.

The server's operator, whoever runs it, has command lines of its own
(:mod:`backgammon_server.bots_cli` and :mod:`backgammon_server.guests_cli`):
:func:`build_operator` wires the use cases that register outside bots, issue and
revoke their tokens, and set up a match between two bots (BG-60), and that remove the
guests that never played, over the same store.
They are not part of :class:`Application`, so no route can reach them; the application
holds only what the Bot API calls (BG-50, BG-60): the verifier of a presented token,
the bots' decisions and matches, and the limiter of each token's calls (BG-49, ADR-010),
and what the cookie routes need (BG-52): the session policy that the settings fix, and
the limiters of guest creation, cookie calls and match starts. The command lines may
not import an adapter, so this module re-exports the settings and the storage error
they need.

The app's lifespan starts the server before it takes requests
(:func:`start_application`): it seeds the built-in bots, then resumes the matches that
wait on a bot, whose decisions a restart interrupted (BG-36). Every command of a match
goes through its match session (BG-22), which asks the built-in bots' agents for their
decisions: one process pool runs their policies. The built-in bots are the catalogue's
(BG-63): the whole ladder, from Random to the TD network at two plies, and the bots of
the TD variants beside it (BG-88), each a user the server seeds and an agent in the
pool. When the server stops,
:func:`shutdown_application` closes the sessions, waits for the usage records, closes
the pool, then the database.

Claude joins the catalogue as three bots, one per model (BG-65, ADR-014), only when the
``llm`` extra is installed and ``BG_ANTHROPIC_API_KEY`` is set
(:func:`claude_client_from`), and ChatGPT as two, after them, with
``BG_OPENAI_API_KEY`` (:func:`openai_client_from`, BG-84). This is the only module of
the server that imports :mod:`backgammon_ai.llm`, whose agent, settings and prices need
no SDK; a provider's SDK is imported only to build its client, with a key. Each paid
seat is a :class:`~backgammon_server.infrastructure.llm.MeteredSeat` around BG-34's
agent, built per match with the match's difficulty; the operator's kill switch and daily
budget guard every call of every provider
(:class:`~backgammon_server.application.LlmGuard`: one switch and one budget, and
``BG_OPENAI_KILL_SWITCH`` for ChatGPT alone), and each call's cost, at the list price of
:mod:`backgammon_ai.llm.pricing`, is recorded (:func:`usage_of`). Without the extra or a
key, nothing about that provider is listed; its users are seeded all the same, and the
heuristic bot plays its stored matches.

The arena (BG-67, ADR-017) lets a guest start an exhibition between any two bots of the
catalogue, Claude included: the match sessions seat an exhibition's bots through an
:class:`~backgammon_server.infrastructure.arena.ArenaSeating`, which builds them over a
process pool of the arena's own, each paced (``BG_ARENA_PACE``), and the guests' bots
as before. The arena's limits and the same guards as a match against Claude bound what
it costs; anyone with a session watches an exhibition on its match's socket, as a
watcher that cannot act.

The metrics (BG-74, ADR-018) are built here too, and only when ``BG_METRICS_ENABLED``
says so: one :class:`~backgammon_server.infrastructure.metrics.PrometheusMetrics`, which
the use cases, the match sessions, the seatings (:class:`~backgammon_server.
infrastructure.timed.TimedSeating`) and the delivery layer record to through the
application's port, and which ``GET /metrics`` serves. What is a level and not an event,
the pools' load, the live sessions, the database and the day's spend, is read at each
scrape by :func:`server_sampler`. Off, every part records to
:data:`~backgammon_server.application.metrics.NO_METRICS` and the route does not exist.
"""

import asyncio
import logging
import os
from collections.abc import AsyncIterator, Callable, Iterable, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final, Literal

from fastapi import FastAPI

from backgammon_ai.agent import Agent
from backgammon_ai.llm.agent import ClaudeAgent, LlmAgent, LlmCall, OpenAIAgent
from backgammon_ai.llm.client import LlmClient
from backgammon_ai.llm.pricing import PRICES, TokenUsage, cost_usd
from backgammon_ai.llm.settings import (
    MAX_TOKENS,
    ClaudeSettings,
    Difficulty,
    LlmSettings,
    OpenAISettings,
)
from backgammon_ai.policies import HeuristicPolicy
from backgammon_ai.pool import PolicyPool
from backgammon_ai.td import warm_models
from backgammon_server.api import (
    DATABASE_TIMEOUT,
    BotChannels,
    DatabaseProbe,
    MatchChannels,
    SessionCookie,
    create_api,
    mount_single_page_app,
)
from backgammon_server.application import (
    CALL_OUTCOMES,
    DIFFICULTIES,
    BotSeating,
    CallOutcome,
    Catalogue,
    CatchUp,
    CleanUpGuests,
    CleanUpLlmUsage,
    Clock,
    CreateGuest,
    DailyBudget,
    DiceSource,
    ExhibitionLimits,
    FallbackNotice,
    FixedSeating,
    GetBotMatch,
    GetMatchReplay,
    GetMatchSnapshot,
    GetParticipation,
    GetWatching,
    HandleTurnCommand,
    IdSource,
    IssueBotToken,
    KillSwitch,
    ListBotCatalogue,
    ListBotDecisions,
    ListBotMatches,
    ListBots,
    ListExhibitions,
    ListMyMatches,
    LlmGuard,
    LlmUsage,
    MatchId,
    MatchSessions,
    NoticeSink,
    PositionAnalyser,
    RateLimiter,
    ReadLlmStatus,
    RegisterBot,
    ResolvePrincipal,
    RevokeBotToken,
    SeatOptions,
    SessionPolicy,
    SessionPorts,
    SetLlmSwitch,
    SetUpBotMatch,
    StartBotMatch,
    StartExhibition,
    StartMatch,
    TokenCounts,
    TokenSource,
    UnitOfWorkFactory,
    UsageRecorder,
    User,
    UserId,
    VerifyBotToken,
)
from backgammon_server.application import Difficulty as LevelName
from backgammon_server.application.logs import event
from backgammon_server.application.metrics import (
    NO_METRICS,
    Metrics,
    MetricsExposition,
    PoolSample,
    Sample,
    Sampler,
)
from backgammon_server.infrastructure.analysis import champion_analyser
from backgammon_server.infrastructure.arena import ArenaSeating, PacedSeating
from backgammon_server.infrastructure.catalogue import (
    BOT_DEADLINE,
    RANDOM_BOT_ID,
    BotTuning,
    BuiltInCatalogue,
    CatalogueEntry,
    CatalogueSeating,
    built_in_entries,
    users_of,
)
from backgammon_server.infrastructure.clock import SystemClock
from backgammon_server.infrastructure.commentary import with_analysis
from backgammon_server.infrastructure.decisions import LocalDecisionBus
from backgammon_server.infrastructure.dice import SecureDiceSource
from backgammon_server.infrastructure.events import LocalEventBus
from backgammon_server.infrastructure.ids import RandomIdSource
from backgammon_server.infrastructure.limits import InMemoryRateLimiter
from backgammon_server.infrastructure.llm import (
    CLAUDE_MODELS,
    OPENAI_MODELS,
    PAID_MODELS,
    LlmModel,
    MeteredSeat,
    StandbySeat,
)
from backgammon_server.infrastructure.logs import configure_logging
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.metrics import PrometheusMetrics
from backgammon_server.infrastructure.postgres import (
    InvalidDatabaseUrlError,
    PostgresDatabase,
    StorageError,
)
from backgammon_server.infrastructure.ratings import Ratings, read_ratings
from backgammon_server.infrastructure.settings import Settings, SettingsError
from backgammon_server.infrastructure.timed import TimedSeating
from backgammon_server.infrastructure.tokens import (
    RandomTokenSource,
    Sha256SessionHasher,
)

__all__ = [
    "BOT_CALLS_PER_MINUTE",
    "BOT_DEADLINE",
    "CALL_ATTEMPTS",
    "CALL_INPUT_BOUND",
    "COOKIE_CALLS_PER_MINUTE",
    "EXHIBITION_STARTS_PER_HOUR",
    "MATCH_STARTS_PER_HOUR",
    "RANDOM_BOT_ID",
    "Application",
    "Database",
    "Operator",
    "Ratings",
    "Settings",
    "SettingsError",
    "StorageError",
    "build_application",
    "build_operator",
    "built_in_agents",
    "built_in_bots",
    "call_bound",
    "catalogue_bot_ids",
    "claude_client_from",
    "claude_entries",
    "close_operator",
    "create_app",
    "database_for",
    "database_probe",
    "log_notice",
    "openai_client_from",
    "openai_entries",
    "seed_users",
    "server_sampler",
    "session_policy",
    "shutdown_application",
    "standby_entries",
    "start_application",
    "usage_of",
]

_LOGGER: Final = logging.getLogger(__name__)

BOT_CALLS_PER_MINUTE: Final = 1200
"""How many calls each bot token may make in any minute: REST requests, socket
handshakes, ``hello`` and commands alike (spec BG-50, Q009)."""

COOKIE_CALLS_PER_MINUTE: Final = 600
"""How many REST calls each guest may make in any minute, whatever the route: a page
makes a handful a game, since the game itself goes over the socket (BG-52, Q008)."""

MATCH_STARTS_PER_HOUR: Final = 60
"""How many matches each guest may start in any hour: a match against the Random bot
lasts minutes (BG-52, Q008)."""

EXHIBITION_STARTS_PER_HOUR: Final = 20
"""How many exhibitions each guest may start in any hour: one plays at a time, and a
short one lasts minutes (BG-67, spec Q005)."""

CALL_INPUT_BOUND: Final = 10_000
"""The input tokens a paid call's bound allows for: the cached instructions and the
longest decision, with room to spare (spec BG-65, Q003)."""

CALL_ATTEMPTS: Final = 2
"""The attempts a paid call's bound allows for: the call, and the server-side fallback
that answers a refusal within it."""

_API_KEY_VARIABLE: Final = "BG_ANTHROPIC_API_KEY"
"""The variable of the Anthropic API key, which only the llm extra reads."""

_OPENAI_KEY_VARIABLE: Final = "BG_OPENAI_API_KEY"
"""The variable of the OpenAI API key, which only the llm extra reads (BG-84)."""

type Database = InMemoryDatabase | PostgresDatabase
"""Where the server keeps its data: PostgreSQL, or memory when no database is set."""


def built_in_bots(created_at: datetime) -> tuple[User, ...]:
    """Return the users of the built-in bots, which the server seeds when it starts.

    Bots are users, so seats, history and ratings work the same way for them. The
    built-in ones belong to nobody: the whole ladder, weakest first (BG-63), the bots of
    the TD variants (BG-88), then the Claude bots and the ChatGPT bots, which are seeded
    whether or not this server can call their providers (BG-65, BG-84).

    :param created_at: When they are created: when the server first starts.
    """
    return users_of((*built_in_entries(), *standby_entries(log_notice)), created_at)


def log_notice(notice: FallbackNotice) -> None:
    """Log a seat's notice that its paid model stops playing for now (BG-65).

    The seat also says the notice with the decision it returns, so that it is stored
    beside the event and shown in the match (BG-66); the log keeps a line of it too.

    :param notice: The notice.
    """
    _LOGGER.info(
        "match %s: %s falls back to the heuristic bot (%s)",
        notice.match_id,
        notice.bot_id,
        notice.reason,
        extra=event("llm.fallback", bot_id=notice.bot_id, reason=notice.reason),
    )


def standby_entries(
    notices: NoticeSink, models: Sequence[LlmModel] = PAID_MODELS
) -> tuple[CatalogueEntry, ...]:
    """Return the paid bots' stand-ins, for a server that cannot call their provider.

    They are not the catalogue's: they seed the paid users and play the stored matches
    with the heuristic bot, so that none waits on a bot that cannot play.

    :param notices: Takes each seat's notice.
    :param models: The paid bots to stand in for; every one by default (Claude's, then
        ChatGPT's).
    """

    def entry(model: LlmModel) -> CatalogueEntry:
        """Return the stand-in of one paid bot."""

        def seat(pool: PolicyPool, tuning: BotTuning, options: SeatOptions) -> Agent:
            """Build the stand-in's seat; it needs neither the pool nor the tuning."""
            del pool, tuning
            return StandbySeat(
                bot_id=model.bot_id,
                match_id=options.match_id,
                notices=notices,
                name=model.display_name,
            )

        return CatalogueEntry(
            id=model.bot_id,
            display_name=model.display_name,
            summary=model.summary,
            rating_key=None,
            seat=seat,
            available=_never,
            metered=True,
            hidden_when_unavailable=True,
            commentary="comment",
        )

    return tuple(entry(model) for model in models)


async def _never() -> bool:
    """Say that a bot this server cannot call never plays."""
    return False


def claude_client_from(environ: Mapping[str, str]) -> LlmClient | None:
    """Return the Claude client, when the ``llm`` extra is installed and a key is set.

    Only :func:`backgammon_ai.llm.environment.client_from_environ` reads the key; this
    function only tells whether ``BG_ANTHROPIC_API_KEY`` holds anything, and never logs
    it. A key without the extra is logged, since Claude is then not offered.

    :param environ: The environment, such as :data:`os.environ`.
    :return: The client on the Anthropic SDK; ``None`` without the extra or the key.
    """
    if not environ.get(_API_KEY_VARIABLE, "").strip():
        return None
    try:
        from backgammon_ai.llm.environment import (  # noqa: PLC0415 - the llm extra's SDK
            client_from_environ,
        )
    except ImportError:
        _warn_without_the_extra(_API_KEY_VARIABLE, "Claude")
        return None
    return client_from_environ(environ)


def openai_client_from(environ: Mapping[str, str]) -> LlmClient | None:
    """Return the ChatGPT client, when the ``llm`` extra is installed and a key is set.

    As :func:`claude_client_from` for ``BG_OPENAI_API_KEY``: only
    :func:`backgammon_ai.llm.environment.openai_client_from_environ` reads the key, and
    a key without the extra is logged by the variable's name (BG-84).

    :param environ: The environment, such as :data:`os.environ`.
    :return: The client on the OpenAI SDK; ``None`` without the extra or the key.
    """
    if not environ.get(_OPENAI_KEY_VARIABLE, "").strip():
        return None
    try:
        from backgammon_ai.llm.environment import (  # noqa: PLC0415 - the llm extra's SDK
            openai_client_from_environ,
        )
    except ImportError:
        _warn_without_the_extra(_OPENAI_KEY_VARIABLE, "ChatGPT")
        return None
    return openai_client_from_environ(environ)


def _warn_without_the_extra(variable: str, offered: str) -> None:
    """Log that a key is set and the ``llm`` extra is not there, never the key."""
    _LOGGER.warning(
        "%s is set, but the llm extra is not installed: %s is not offered; "
        "install backgammon-server[llm]",
        variable,
        offered,
        extra=event("server.config", variable=variable),
    )


def call_bound(model: str) -> float:
    """Return the most one call to ``model`` can cost, in US dollars.

    The bound is :data:`CALL_ATTEMPTS` attempts, each reading :data:`CALL_INPUT_BOUND`
    input tokens at the dearest input price (a cache write) and writing the output cap
    of BG-34's agent. A call holds it against the day's budget while it runs, and a
    call whose tokens are unknown is recorded at it.

    :param model: A model with a price in :data:`backgammon_ai.llm.pricing.PRICES`.
    :raises UnknownPriceError: If it has none.
    """
    attempt = TokenUsage(cache_write_tokens=CALL_INPUT_BOUND, output_tokens=MAX_TOKENS)
    return CALL_ATTEMPTS * cost_usd(model, attempt)


def usage_of(
    call: LlmCall,
    *,
    provider: str,
    asked: str,
    match_id: MatchId | None,
    at: datetime,
) -> LlmUsage:
    """Return the usage record of one call to a paid model, with its cost.

    The agent prices the call (BG-82's :func:`~backgammon_ai.llm.pricing.call_cost`): as
    the model that answered, or as the model asked when the one that answered, a
    server-side fallback's, has no price. A call that brought nothing back costs its
    bound if it timed out, since the API may have billed it, and nothing if the API
    answered an error.

    :param call: The agent's record of the call.
    :param provider: Who served the model, as the records name it: ``anthropic`` or
        ``openai``.
    :param asked: The model the seat asked, which has a price.
    :param match_id: The match the call decided for.
    :param at: When the call ended.
    """
    outcome = "played" if call.fallback is None else _outcome(call.fallback.value)
    usage = call.usage
    cost = call.cost_usd
    if cost is None:
        cost = call_bound(asked) if outcome == "timeout" else 0.0
    return LlmUsage(
        recorded_at=at,
        provider=provider,
        model=call.model,
        cost_usd=cost,
        outcome=outcome,
        match_id=match_id,
        effort=call.effort,
        tokens=(
            None
            if usage is None
            else TokenCounts(
                input=usage.input_tokens,
                output=usage.output_tokens,
                cache_write=usage.cache_write_tokens,
                cache_read=usage.cache_read_tokens,
            )
        ),
        latency_ms=None if call.latency is None else round(call.latency * 1000),
    )


def _outcome(reason: str) -> CallOutcome:
    """Return the outcome a fallback reason names; an unknown one is an API error."""
    for outcome in CALL_OUTCOMES:
        if outcome == reason:
            return outcome
    return "api_error"


def claude_entries(  # noqa: PLR0913 (the guards and the settings, all keyword-only)
    client: LlmClient,
    *,
    guard: LlmGuard,
    recorder: UsageRecorder,
    settings: Settings,
    clock: Clock,
    notices: NoticeSink,
) -> tuple[CatalogueEntry, ...]:
    """Return the catalogue entries of the three Claude bots, one per model.

    Each seat is built per match, at the match's difficulty (the settings' default when
    it has none): a :class:`~backgammon_server.infrastructure.llm.MeteredSeat` whose
    agent, built for each decision, is BG-34's Claude agent with the heuristic bot as
    its fallback and the seat's gate before its call; the guard, the deadline and the
    recorder watch it. The three are listed while the guard would let the dearest
    model's call start, so that they appear and disappear together.

    :param client: The client every Claude call goes through.
    :param guard: The operator's kill switch and daily budget.
    :param recorder: Records each call.
    :param settings: The default difficulty and the deadline.
    :param clock: Tells when each call ended.
    :param notices: Takes each seat's notice.
    """
    return _llm_entries(
        CLAUDE_MODELS,
        client=client,
        agent_type=ClaudeAgent,
        settings_type=ClaudeSettings,
        default_difficulty=settings.claude_difficulty,
        guard=guard,
        recorder=recorder,
        settings=settings,
        clock=clock,
        notices=notices,
    )


def openai_entries(  # noqa: PLR0913 (the guards and the settings, all keyword-only)
    client: LlmClient,
    *,
    guard: LlmGuard,
    recorder: UsageRecorder,
    settings: Settings,
    clock: Clock,
    notices: NoticeSink,
) -> tuple[CatalogueEntry, ...]:
    """Return the catalogue entries of the two ChatGPT bots, one per model (BG-84).

    They are Claude's entries (:func:`claude_entries`) with OpenAI's agent and
    settings: the same seat, the same recorder, the guard of the caller's choosing and
    ChatGPT's default difficulty. The two are listed while the guard would let the
    dearest model's call start.

    :param client: The client every ChatGPT call goes through.
    :param guard: The guard of ChatGPT: the shared switch and budget, and
        ``BG_OPENAI_KILL_SWITCH`` (:meth:`~backgammon_server.application.LlmGuard.
        for_provider`).
    :param recorder: Records each call.
    :param settings: The default difficulty and the deadline.
    :param clock: Tells when each call ended.
    :param notices: Takes each seat's notice.
    """
    return _llm_entries(
        OPENAI_MODELS,
        client=client,
        agent_type=OpenAIAgent,
        settings_type=OpenAISettings,
        default_difficulty=settings.openai_difficulty,
        guard=guard,
        recorder=recorder,
        settings=settings,
        clock=clock,
        notices=notices,
    )


def _llm_entries(  # noqa: PLR0913 (one provider's parts, all keyword-only)
    models: Sequence[LlmModel],
    *,
    client: LlmClient,
    agent_type: type[LlmAgent],
    settings_type: type[LlmSettings],
    default_difficulty: LevelName,
    guard: LlmGuard,
    recorder: UsageRecorder,
    settings: Settings,
    clock: Clock,
    notices: NoticeSink,
) -> tuple[CatalogueEntry, ...]:
    """Return the entries of one provider's paid bots: written once for every provider.

    :param models: The provider's bots, one per model.
    :param client: The client every call goes through.
    :param agent_type: The provider's agent, which names it in the logs.
    :param settings_type: The provider's settings, which turn a difficulty into the
        effort of its calls.
    :param default_difficulty: The difficulty of a match that chooses none.
    :param guard: The guard of the provider's calls.
    :param recorder: Records each call.
    :param settings: The deadline.
    :param clock: Tells when each call ended.
    :param notices: Takes each seat's notice.
    """
    dearest = max(call_bound(model.model) for model in models)

    async def available() -> bool:
        """Say whether the guard lets the dearest call of the provider start now."""
        return await guard.refusal(dearest) is None

    def entry(model: LlmModel) -> CatalogueEntry:
        """Return one paid bot's entry."""
        bound = call_bound(model.model)

        def seat(pool: PolicyPool, tuning: BotTuning, options: SeatOptions) -> Agent:
            """Build the seat of one match: the agent at its difficulty, watched."""
            del pool, tuning
            difficulty = Difficulty(options.difficulty or default_difficulty)
            asked = settings_type(model=model.model, difficulty=difficulty)
            match_id = options.match_id

            def on_call(call: LlmCall) -> None:
                """Record the call, with its cost."""
                recorder.record(
                    usage_of(
                        call,
                        provider=model.provider,
                        asked=model.model,
                        match_id=match_id,
                        at=clock.now(),
                    )
                )

            def agent_for(gate: Callable[[], None]) -> Agent:
                """Build the agent of one decision, with the seat's gate."""
                return agent_type(
                    client,
                    settings=asked,
                    fallback=HeuristicPolicy(),
                    on_call=on_call,
                    before_call=gate,
                )

            return MeteredSeat(
                agent_for,
                bot_id=model.bot_id,
                match_id=match_id,
                provider=model.provider,
                model=model.model,
                effort=asked.effort,
                bound_usd=bound,
                guard=guard,
                recorder=recorder,
                deadline=settings.llm_deadline,
                notices=notices,
                clock=clock,
                name=model.display_name,
            )

        return CatalogueEntry(
            id=model.bot_id,
            display_name=model.display_name,
            summary=model.summary,
            rating_key=None,
            seat=seat,
            available=available,
            difficulties=DIFFICULTIES,
            default_difficulty=default_difficulty,
            metered=True,
            hidden_when_unavailable=True,
            commentary="comment",
        )

    return tuple(entry(model) for model in models)


def built_in_agents(
    pool: PolicyPool, tuning: BotTuning | None = None
) -> Mapping[UserId, Agent]:
    """Return the agents that decide for the built-in bots, thinking in ``pool``.

    When the pool cannot decide in time, the heuristic bot decides instead (BG-32):
    in-process, on the event loop, in a fraction of a millisecond typically, and in
    about a twentieth of a second in the worst position measured.

    :param pool: The process pool every bot shares.
    :param tuning: The deadline and the budget; the benchmarks' defaults unless given.
    """
    catalogue = BuiltInCatalogue(built_in_entries())
    return catalogue.agents(pool, BotTuning() if tuning is None else tuning)


def catalogue_bot_ids() -> frozenset[str]:
    """Return the ids of the built-in bots: the only bots a metric's label names.

    They are the ladder, the TD variants' bots and the paid bots, Claude's and
    ChatGPT's (BG-63, BG-88, BG-65, BG-84). The metrics count every other bot as
    ``external`` (ADR-018): an outside bot's id is its operator's choice, and a label
    never takes one.
    """
    return frozenset(
        {str(entry.id) for entry in built_in_entries()}
        | {str(model.bot_id) for model in PAID_MODELS}
    )


def server_sampler(
    *,
    database: Database,
    sessions: MatchSessions,
    pools: Mapping[Literal["guests", "arena"], PolicyPool],
    budget: DailyBudget,
) -> Sampler:
    """Return what reads the server's levels each time the metrics are scraped (BG-74).

    :param database: The store, which :func:`database_probe` asks as the health
        check does.
    :param sessions: The match sessions, which know how many are live.
    :param pools: The process pools, by whose they are.
    :param budget: The day's budget, which knows what the paid calls have cost.
    :return: A sampler: it asks the database within the health check's time, and reads
        the day's spend, leaving it out when the store cannot give it.
    """
    probe = database_probe(database)
    storage: Literal["memory", "postgresql"] = (
        "postgresql" if isinstance(database, PostgresDatabase) else "memory"
    )

    async def database_answers() -> bool:
        """Ask the database as the health check does: too slow is down."""
        if probe is None:
            return True
        try:
            async with asyncio.timeout(DATABASE_TIMEOUT):
                return await probe()
        except TimeoutError:
            return False

    async def spent() -> float | None:
        """Read the day's spend; ``None`` when the store cannot give it."""
        try:
            return await budget.spent_today()
        except Exception:  # the budget fails closed and logs it; a gauge is left out
            return None

    async def sample() -> Sample:
        """Read the levels now."""
        loads = {kind: pool.load() for kind, pool in pools.items()}
        return Sample(
            storage=storage,
            database_up=await database_answers(),
            sessions=len(sessions.active),
            exhibitions=sessions.exhibitions_running,
            pools=tuple(
                PoolSample(
                    kind=kind, workers=load.workers, busy=load.busy, queued=load.queued
                )
                for kind, load in loads.items()
            ),
            llm_budget_usd=budget.limit_usd,
            llm_spent_usd=await spent(),
        )

    return sample


def database_for(settings: Settings) -> Database:
    """Return the store the settings name: PostgreSQL, or a new in-memory database.

    A PostgreSQL database connects on its first unit of work, so building it connects
    to nothing: the app's lifespan does, inside the event loop that serves it. Only
    development may go without a database: production promises that matches survive a
    restart (BG-37).

    :param settings: The server's settings, whose ``database_url`` names the database.
    :raises SettingsError: If production names no database, or ``BG_DATABASE_URL``
        names no PostgreSQL database; the message names the variable, or the scheme,
        never the URL.
    """
    if settings.database_url is None:
        if settings.env == "production":
            msg = (
                "the server cannot run with these settings: BG_DATABASE_URL: "
                "production keeps its data in PostgreSQL, so set it, or set "
                "BG_ENV=development to keep everything in memory"
            )
            raise SettingsError(msg)
        return InMemoryDatabase()
    try:
        return PostgresDatabase(settings.database_url.get_secret_value())
    except InvalidDatabaseUrlError as error:
        msg = f"the server cannot run with these settings: BG_DATABASE_URL: {error}"
        raise SettingsError(msg) from error


def database_probe(database: Database) -> DatabaseProbe | None:
    """Return what tells the health check whether ``database`` answers.

    :param database: The server's store.
    :return: A probe that pings PostgreSQL and logs why it does not answer, never the
        URL; none for the in-memory database, which answers while the server runs.
    """
    if isinstance(database, InMemoryDatabase):
        return None
    postgres = database

    async def answers() -> bool:
        """Ping the database: a storage error means that it does not answer."""
        try:
            await postgres.ping()
        except StorageError as error:
            _LOGGER.warning(
                "the database does not answer the health check: %s",
                error,
                extra=event("health.database"),
            )
            return False
        return True

    return answers


@dataclass(frozen=True, slots=True, kw_only=True)
class Application:
    """The wired server: its use cases, its match sessions, and the buses of delivery.

    :param create_guest: Creates a guest and its session.
    :param resolve_principal: Turns a session id into a principal, and slides the
        session of a guest in use (BG-52).
    :param verify_bot_token: Turns a presented bot token into the bot's principal; the
        Bot API calls it (BG-50).
    :param list_bot_decisions: Lists the decisions a bot owes across its matches; the
        Bot API's long-poll and socket call it (BG-50).
    :param list_bot_matches: Lists a bot's own matches, newest first, with what the bot
        owes in each (BG-60).
    :param get_bot_match: Reads one of a bot's matches in detail, with the decision it
        owes (BG-60).
    :param start_bot_match: Starts a match between a bot and a built-in bot (BG-50).
    :param list_bot_catalogue: Lists the built-in bots in order of strength, with their
        ratings (BG-63).
    :param catalogue: The built-in bots, which the match starts check.
    :param bot_calls: Counts each bot token's calls, at most
        :data:`BOT_CALLS_PER_MINUTE` a minute (BG-50).
    :param guest_creations: Counts the guests each client address creates, at most
        ``BG_GUEST_SESSIONS_PER_HOUR`` an hour (BG-52).
    :param session_calls: Counts each guest's cookie calls, at most
        :data:`COOKIE_CALLS_PER_MINUTE` a minute (BG-52).
    :param match_starts: Counts each guest's match starts, at most
        :data:`MATCH_STARTS_PER_HOUR` an hour (BG-52).
    :param start_match: Starts a match against a bot or in hot-seat.
    :param handle_turn_command: Carries out every seat's action.
    :param get_match_snapshot: Reads a match.
    :param list_my_matches: Lists a guest's own matches, newest first (BG-44).
    :param get_match_replay: Reads a page of a match's replay (BG-44).
    :param get_participation: Returns a participant's place in its match.
    :param get_watching: Returns a watcher's place in an exhibition (BG-67).
    :param start_exhibition: Starts an exhibition between two bots of the catalogue,
        under the arena's limits (BG-67).
    :param list_exhibitions: Lists the live and the recent exhibitions (BG-67).
    :param exhibition_starts: Counts each guest's exhibition starts, at most
        :data:`EXHIBITION_STARTS_PER_HOUR` an hour (BG-67).
    :param catch_up: Tells a participant, or a watcher, what it missed.
    :param events: The bus the use cases publish to; delivery adds its listeners.
    :param decisions: The bus the match sessions tell client seats through; delivery
        adds its listeners.
    :param match_sessions: The single writer of each active match: delivery sends
        every turn command through it, rather than to ``handle_turn_command``.
    :param analyser: The port to the TD network, or ``None`` when the server has no
        champion: replays then carry no analysis (BG-64).
    :param llm_guard: The operator's kill switch and daily budget, which guard every
        paid model call (BG-65).
    :param usage_recorder: Records each paid call, off the decision's path.
    :param pool: The process pool the built-in bots think in for the guests' matches.
    :param arena_pool: The arena's own process pool: the bots of the exhibitions think
        there, so a show never queues a guest's decision (BG-67).
    :param database: Where the server keeps its data.
    :param bots: The built-in bots, which :func:`start_application` seeds.
    :param metrics: What the server records its requests, sockets, commands, decisions,
        paid calls and exhibitions to; nothing when ``BG_METRICS_ENABLED`` is off
        (BG-74).
    :param exposition: Serves what ``metrics`` recorded at ``GET /metrics``; ``None``
        when the metrics are off.
    """

    create_guest: CreateGuest
    resolve_principal: ResolvePrincipal
    verify_bot_token: VerifyBotToken
    list_bot_decisions: ListBotDecisions
    list_bot_matches: ListBotMatches
    get_bot_match: GetBotMatch
    start_bot_match: StartBotMatch
    list_bot_catalogue: ListBotCatalogue
    catalogue: Catalogue
    bot_calls: RateLimiter
    guest_creations: RateLimiter
    session_calls: RateLimiter
    match_starts: RateLimiter
    start_match: StartMatch
    handle_turn_command: HandleTurnCommand
    get_match_snapshot: GetMatchSnapshot
    list_my_matches: ListMyMatches
    get_match_replay: GetMatchReplay
    get_participation: GetParticipation
    get_watching: GetWatching
    start_exhibition: StartExhibition
    list_exhibitions: ListExhibitions
    exhibition_starts: RateLimiter
    catch_up: CatchUp
    events: LocalEventBus
    decisions: LocalDecisionBus
    match_sessions: MatchSessions
    analyser: PositionAnalyser | None
    llm_guard: LlmGuard
    usage_recorder: UsageRecorder
    pool: PolicyPool
    arena_pool: PolicyPool
    database: Database
    bots: tuple[User, ...]
    metrics: Metrics
    exposition: MetricsExposition | None


def build_application(  # noqa: PLR0913
    *,
    database: Database | None = None,
    dice: DiceSource | None = None,
    clock: Clock | None = None,
    ids: IdSource | None = None,
    agents: Mapping[UserId, Agent] | None = None,
    tokens: TokenSource | None = None,
    settings: Settings | None = None,
    analyser: PositionAnalyser | None = None,
    ratings: Ratings | None = None,
    claude_client: LlmClient | None = None,
    openai_client: LlmClient | None = None,
    notices: NoticeSink | None = None,
    metrics: PrometheusMetrics | None = None,
) -> Application:
    """Build the server over a store: the adapters, then the use cases.

    Building connects to nothing and stores nothing: :func:`start_application` seeds
    the built-in bots and resumes their matches.

    :param database: Where the server keeps its data; a new, empty in-memory database
        unless given.
    :param dice: The dice source; unpredictable dice from :mod:`secrets` unless given,
        so that tests and reproducible runs can pass seeded ones.
    :param clock: The clock; the system's, in UTC, unless given.
    :param ids: The id source; random ids unless given.
    :param agents: The agent of each bot user that decides in the server; the built-in
        bots', thinking in the application's pool (the arena's, for an exhibition's
        seats, paced), unless given, as tests do: then the same agents play both.
    :param tokens: The bot token source, which hashes what a bot presents; the real
        one unless given.
    :param settings: The settings the use cases read: how long a session lasts and how
        it slides, and how many guests an address may create; those of an empty
        environment unless given.
    :param analyser: The analyser of positions, which replays and the commentary ask;
        the committed champion's unless given, loaded once for the process: if it
        cannot be loaded the server has no analyser, says so in its log, and goes on
        (BG-64).
    :param ratings: The ratings of the catalogue's bots and the run behind them; the
        committed report's unless given, which is left out, and logged, when it cannot
        be read (BG-63).
    :param claude_client: The client the Claude bots call through
        (:func:`claude_client_from`, or a fake in tests); without one, the catalogue has
        no Claude bot and stand-ins play the stored Claude matches (BG-65).
    :param openai_client: The client the ChatGPT bots call through
        (:func:`openai_client_from`, or a fake in tests); without one, the catalogue has
        no ChatGPT bot and stand-ins play the stored ChatGPT matches (BG-84).
    :param notices: Takes the notice of a paid model's seat that falls back for a whole
        match; logged unless given (:func:`log_notice`).
    :param metrics: The metrics the server records to and serves; when none is given, a
        new one if the settings turn them on (``BG_METRICS_ENABLED``), and no metrics
        at all otherwise (BG-74).
    :return: Every use case, wired to the same database and buses. The built-in bots a
        match may be started against are the catalogue's: the whole ladder, and the
        Claude and ChatGPT bots when their clients are given.
    """
    the_settings = Settings() if settings is None else settings
    policy = session_policy(the_settings)
    hasher = Sha256SessionHasher()
    the_database = InMemoryDatabase() if database is None else database
    the_dice = SecureDiceSource() if dice is None else dice
    the_clock = SystemClock() if clock is None else clock
    the_ids = RandomIdSource() if ids is None else ids
    the_tokens = RandomTokenSource() if tokens is None else tokens
    the_analyser = champion_analyser() if analyser is None else analyser
    if metrics is None and the_settings.metrics_enabled:
        metrics = PrometheusMetrics(bots=catalogue_bot_ids(), models=PRICES)
    recording: Metrics = NO_METRICS if metrics is None else metrics
    events = LocalEventBus()
    unit_of_work = the_database.unit_of_work
    handle_turn_command = HandleTurnCommand(
        unit_of_work=unit_of_work,
        publisher=events,
        dice=the_dice,
        clock=the_clock,
        metrics=recording,
    )
    decisions = LocalDecisionBus()
    pool = PolicyPool(workers=the_settings.pool_workers, initializer=warm_models)
    arena_pool = PolicyPool(workers=the_settings.arena_workers, initializer=warm_models)
    the_notices = log_notice if notices is None else notices
    budget = DailyBudget(
        usage=the_database.llm_usage,
        clock=the_clock,
        limit_usd=the_settings.llm_daily_budget_usd,
    )
    llm_guard = LlmGuard(
        switch=KillSwitch(
            settings=the_database.operator_settings,
            clock=the_clock,
            initial=the_settings.claude_kill_switch,
        ),
        budget=budget,
    )
    recorder = UsageRecorder(
        usage=the_database.llm_usage, budget=budget, metrics=recording
    )
    claude = (
        standby_entries(the_notices, CLAUDE_MODELS)
        if claude_client is None
        else claude_entries(
            claude_client,
            guard=llm_guard,
            recorder=recorder,
            settings=the_settings,
            clock=the_clock,
            notices=the_notices,
        )
    )
    chatgpt = (
        standby_entries(the_notices, OPENAI_MODELS)
        if openai_client is None
        else openai_entries(
            openai_client,
            guard=llm_guard.for_provider(off=the_settings.openai_kill_switch),
            recorder=recorder,
            settings=the_settings,
            clock=the_clock,
            notices=the_notices,
        )
    )
    ladder = built_in_entries()
    if the_analyser is not None:
        ladder = with_analysis(ladder, the_analyser)
    listed = (
        *ladder,
        *(() if claude_client is None else claude),
        *(() if openai_client is None else chatgpt),
    )
    catalogue = BuiltInCatalogue(listed, read_ratings() if ratings is None else ratings)
    tuning = BotTuning(
        deadline=the_settings.bot_deadline, budget=the_settings.bot_budget
    )
    seated = (*ladder, *claude, *chatgpt)

    def timed(seating: BotSeating) -> BotSeating:
        """Time the decisions of the seating's agents, when the metrics are on."""
        return seating if metrics is None else TimedSeating(seating, metrics=metrics)

    guests_seating = timed(
        CatalogueSeating(seated, pool=pool, tuning=tuning)
        if agents is None
        else FixedSeating(agents)
    )
    arena_seating = (
        timed(CatalogueSeating(seated, pool=arena_pool, tuning=tuning))
        if agents is None
        else guests_seating
    )
    the_agents = ArenaSeating(
        guests=guests_seating,
        arena=PacedSeating(arena_seating, pace=the_settings.arena_pace),
    )
    match_sessions = MatchSessions(
        ports=SessionPorts(
            handle_turn_command=handle_turn_command,
            unit_of_work=unit_of_work,
            notifier=decisions,
            ids=the_ids,
            metrics=recording,
        ),
        agents=the_agents,
    )
    if metrics is not None:
        metrics.sample_with(
            server_sampler(
                database=the_database,
                sessions=match_sessions,
                pools={"guests": pool, "arena": arena_pool},
                budget=budget,
            )
        )
    return Application(
        create_guest=CreateGuest(
            unit_of_work=unit_of_work,
            clock=the_clock,
            ids=the_ids,
            hasher=hasher,
            policy=policy,
        ),
        resolve_principal=ResolvePrincipal(
            unit_of_work=unit_of_work, clock=the_clock, hasher=hasher, policy=policy
        ),
        verify_bot_token=VerifyBotToken(
            unit_of_work=unit_of_work, clock=the_clock, tokens=the_tokens
        ),
        list_bot_decisions=ListBotDecisions(
            unit_of_work=unit_of_work, sessions=match_sessions
        ),
        list_bot_matches=ListBotMatches(
            unit_of_work=unit_of_work, sessions=match_sessions
        ),
        get_bot_match=GetBotMatch(unit_of_work=unit_of_work, sessions=match_sessions),
        start_bot_match=StartBotMatch(
            unit_of_work=unit_of_work,
            publisher=events,
            clock=the_clock,
            ids=the_ids,
            sessions=match_sessions,
            catalogue=catalogue,
        ),
        list_bot_catalogue=ListBotCatalogue(catalogue=catalogue),
        catalogue=catalogue,
        bot_calls=InMemoryRateLimiter(
            limit=BOT_CALLS_PER_MINUTE, window=timedelta(minutes=1), clock=the_clock
        ),
        guest_creations=InMemoryRateLimiter(
            limit=the_settings.guest_sessions_per_hour,
            window=timedelta(hours=1),
            clock=the_clock,
        ),
        session_calls=InMemoryRateLimiter(
            limit=COOKIE_CALLS_PER_MINUTE, window=timedelta(minutes=1), clock=the_clock
        ),
        match_starts=InMemoryRateLimiter(
            limit=MATCH_STARTS_PER_HOUR, window=timedelta(hours=1), clock=the_clock
        ),
        start_match=StartMatch(
            unit_of_work=unit_of_work,
            publisher=events,
            clock=the_clock,
            ids=the_ids,
            catalogue=catalogue,
        ),
        handle_turn_command=handle_turn_command,
        get_match_snapshot=GetMatchSnapshot(unit_of_work=unit_of_work),
        list_my_matches=ListMyMatches(unit_of_work=unit_of_work),
        get_match_replay=GetMatchReplay(
            unit_of_work=unit_of_work, analyser=the_analyser
        ),
        get_participation=GetParticipation(unit_of_work=unit_of_work),
        get_watching=GetWatching(unit_of_work=unit_of_work),
        start_exhibition=StartExhibition(
            unit_of_work=unit_of_work,
            publisher=events,
            clock=the_clock,
            ids=the_ids,
            sessions=match_sessions,
            catalogue=catalogue,
            limits=ExhibitionLimits(
                matches=the_settings.arena_matches,
                paid=the_settings.arena_paid_matches,
            ),
            metrics=recording,
        ),
        list_exhibitions=ListExhibitions(
            unit_of_work=unit_of_work, catalogue=catalogue
        ),
        exhibition_starts=InMemoryRateLimiter(
            limit=EXHIBITION_STARTS_PER_HOUR,
            window=timedelta(hours=1),
            clock=the_clock,
        ),
        catch_up=CatchUp(unit_of_work=unit_of_work),
        events=events,
        decisions=decisions,
        match_sessions=match_sessions,
        analyser=the_analyser,
        llm_guard=llm_guard,
        usage_recorder=recorder,
        pool=pool,
        arena_pool=arena_pool,
        database=the_database,
        bots=users_of(seated, the_clock.now()),
        metrics=recording,
        exposition=metrics,
    )


def session_policy(settings: Settings) -> SessionPolicy:
    """Return how sessions last and slide, as the settings fix it.

    :param settings: The server's settings.
    """
    return SessionPolicy(
        lifetime=timedelta(days=settings.session_lifetime_days),
        renewal=timedelta(hours=settings.session_renewal_hours),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Operator:
    """The operator's use cases, over the store: what the command line calls.

    The operator is whoever runs the server (ADR-010). These use cases take no principal
    and are not in :class:`Application`, which delivery receives: no route reaches them.

    :param register_bot: Registers an outside bot as a user of kind bot.
    :param issue_bot_token: Issues a bot a Bearer token, whose secret comes back once.
    :param list_bots: Lists the bots with their tokens.
    :param revoke_bot_token: Revokes a token by its display prefix.
    :param set_up_bot_match: Sets up a match between two bots, an outside bot and a
        built-in one or two outside bots (BG-60).
    :param clean_up_guests: Removes the guests that never played and whose sessions
        are long gone (BG-52).
    :param set_llm_switch: Turns every paid model off, or on again (BG-65).
    :param read_llm_status: Reads the kill switch and the day's spend per model.
    :param clean_up_llm_usage: Removes the records of the paid calls older than the
        retention.
    :param database: Where the server keeps its data.
    """

    register_bot: RegisterBot
    issue_bot_token: IssueBotToken
    list_bots: ListBots
    revoke_bot_token: RevokeBotToken
    set_up_bot_match: SetUpBotMatch
    clean_up_guests: CleanUpGuests
    set_llm_switch: SetLlmSwitch
    read_llm_status: ReadLlmStatus
    clean_up_llm_usage: CleanUpLlmUsage
    database: Database


def build_operator(
    *,
    database: Database,
    clock: Clock | None = None,
    ids: IdSource | None = None,
    tokens: TokenSource | None = None,
    settings: Settings | None = None,
) -> Operator:
    """Build the operator's use cases over a store.

    Building connects to nothing. A PostgreSQL database must be created, used and closed
    (:func:`close_operator`) inside one event loop.

    :param database: The server's store; only a PostgreSQL one outlives the command.
    :param clock: The clock; the system's, in UTC, unless given.
    :param ids: The id source; random ids unless given.
    :param tokens: The bot token source; the real one unless given.
    :param settings: The settings the use cases read: how long a guest's last session
        must have been expired for the clean-up to remove it, and how long a paid
        call's record is kept; those of an empty environment unless given.
    :return: The use cases, all over ``database``.
    """
    the_clock = SystemClock() if clock is None else clock
    the_ids = RandomIdSource() if ids is None else ids
    the_tokens = RandomTokenSource() if tokens is None else tokens
    the_settings = Settings() if settings is None else settings
    unit_of_work = database.unit_of_work
    built_in = frozenset(bot.id for bot in built_in_bots(the_clock.now()))
    return Operator(
        register_bot=RegisterBot(
            unit_of_work=unit_of_work, clock=the_clock, ids=the_ids
        ),
        issue_bot_token=IssueBotToken(
            unit_of_work=unit_of_work,
            clock=the_clock,
            ids=the_ids,
            tokens=the_tokens,
            built_in=built_in,
        ),
        list_bots=ListBots(unit_of_work=unit_of_work, built_in=built_in),
        revoke_bot_token=RevokeBotToken(unit_of_work=unit_of_work, clock=the_clock),
        set_up_bot_match=SetUpBotMatch(
            unit_of_work=unit_of_work, clock=the_clock, ids=the_ids, built_in=built_in
        ),
        clean_up_guests=CleanUpGuests(
            unit_of_work=unit_of_work,
            clock=the_clock,
            retention=timedelta(days=the_settings.guest_retention_days),
        ),
        set_llm_switch=SetLlmSwitch(
            settings=database.operator_settings, clock=the_clock
        ),
        read_llm_status=ReadLlmStatus(
            settings=database.operator_settings,
            usage=database.llm_usage,
            clock=the_clock,
        ),
        clean_up_llm_usage=CleanUpLlmUsage(
            usage=database.llm_usage,
            clock=the_clock,
            retention=timedelta(days=the_settings.llm_usage_retention_days),
        ),
        database=database,
    )


async def close_operator(operator: Operator) -> None:
    """Close the operator's database connections, once its use cases are done.

    :param operator: The operator :func:`build_operator` built.
    """
    if isinstance(operator.database, PostgresDatabase):
        await operator.database.dispose()


async def seed_users(
    unit_of_work: UnitOfWorkFactory, users: Iterable[User]
) -> tuple[User, ...]:
    """Store each user the store does not hold yet, in one unit of work.

    A user the store holds is kept as it is stored, so seeding again adds nothing: a
    restart finds the same built-in bots, created when the server first started.

    :param unit_of_work: Opens the unit of work.
    :param users: The users, such as the built-in bots.
    :return: The users it added.
    """
    added: list[User] = []
    async with unit_of_work() as uow:
        for user in users:
            if await uow.users.get(user.id) is None:
                await uow.users.add(user)
                added.append(user)
        await uow.commit()
    return tuple(added)


async def start_application(application: Application) -> None:
    """Get the server ready to serve: seed the bots, then resume their matches.

    It says where the data lives, never the database's URL: a warning when it lives in
    memory, since nothing survives a restart then. It seeds the built-in bots
    (:func:`seed_users`), then sweeps the match sessions, which resume the matches
    that wait on a bot (BG-36). Await it once, before the server takes requests, as
    the web app's lifespan does.

    :param application: The application :func:`build_application` built.
    :raises StorageError: If the database does not answer, or is not migrated.
    """
    database = application.database
    if isinstance(database, PostgresDatabase):
        _LOGGER.info(
            "the server keeps its data in PostgreSQL (BG_DATABASE_URL)",
            extra=event("server.storage", storage="postgresql"),
        )
    else:
        _LOGGER.warning(
            "BG_DATABASE_URL is not set: the server keeps its matches, guests and "
            "sessions in memory, and nothing survives a restart",
            extra=event("server.storage", storage="memory"),
        )
    added = await seed_users(database.unit_of_work, application.bots)
    resumed = await application.match_sessions.sweep()
    listed = await application.catalogue.bots()
    _LOGGER.info(
        "the server is ready: %d built-in bots added, %d of %d available, "
        "%d matches resumed",
        len(added),
        sum(bot.available for bot in listed),
        len(listed),
        len(resumed),
        extra=event(
            "server.ready",
            added=len(added),
            available=sum(bot.available for bot in listed),
            total=len(listed),
            resumed=len(resumed),
        ),
    )


async def shutdown_application(application: Application) -> None:
    """Stop the server's match sessions, then its pool's workers, then its database.

    Senders still waiting get ``MatchSessionClosedError``, and bots still thinking are
    cancelled; a worker stuck in a policy is killed. The records of the paid calls are
    written before the database's connections close, last, once no session uses them.
    Call it once the server stops taking requests, for example at the end of the web
    app's lifespan; calling it again does nothing.

    :param application: The application :func:`build_application` built.
    """
    await application.match_sessions.close()
    await application.usage_recorder.close()
    application.pool.close()
    application.arena_pool.close()
    if isinstance(application.database, PostgresDatabase):
        await application.database.dispose()


def create_app(
    environ: Mapping[str, str] | None = None, *, application: Application | None = None
) -> FastAPI:
    """Build the web app that uvicorn serves, with ``--factory``.

    It reads the settings, builds the server over the store they name
    (:func:`database_for`, :func:`build_application`), with the Claude and ChatGPT bots
    when the ``llm`` extra and their API keys let it (:func:`claude_client_from`,
    :func:`openai_client_from`), and puts the REST
    API over its use cases, with the matches' live channels, which listen to the
    application's event and decision buses and admit the pages of the settings' allowed
    origins, the Bot API's channels, which listen to the decision bus (BG-50), and a
    health check that asks the database (:func:`database_probe`), and ``GET /metrics``
    when ``BG_METRICS_ENABLED`` is on, behind the ``BG_METRICS_TOKEN`` if one is set.
    The same allowed origins guard the cookie routes' unsafe requests (BG-52). The
    session cookie is Secure unless the settings turn that off for local development;
    ``random`` names the built-in Random bot. When ``BG_STATIC_DIR`` names a build of
    the frontend, the same app serves it too, with the fallback its routes need
    (:func:`~backgammon_server.api.mount_single_page_app`).

    The app's lifespan starts the server before it takes requests
    (:func:`start_application`). When the server stops, or fails to start, it closes
    the channels' sockets, then shuts the application down
    (:func:`shutdown_application`): its match sessions, its pool's workers, then its
    database.

    :param environ: The environment the ``BG_`` settings come from; the process's own
        unless given. Only the process's own sets up the logs (``BG_LOG_FORMAT``,
        ``BG_LOG_LEVEL``: :func:`~backgammon_server.infrastructure.logs.
        configure_logging`): a caller that passes its own, such as a test or the
        contract export, keeps the logging it has.
    :param application: The server to serve, over its own store; a new one over the
        settings' store unless given. Its store is the caller's choice: the check that
        production has a database applies to the store the settings name.
    :return: The app.
    :raises SettingsError: If a setting is not valid, insecure cookies are asked for
        outside local development, production has no ``BG_DATABASE_URL`` (only
        development may keep its data in memory), ``BG_DATABASE_URL`` names no
        PostgreSQL database, or ``BG_STATIC_DIR`` holds no build.
    """
    the_environ = os.environ if environ is None else environ
    settings = Settings.from_environ(the_environ)
    if environ is None:
        configure_logging(settings, environ=the_environ)
    served = (
        build_application(
            database=database_for(settings),
            settings=settings,
            claude_client=claude_client_from(the_environ),
            openai_client=openai_client_from(the_environ),
        )
        if application is None
        else application
    )
    channels = MatchChannels(
        served,
        allowed_origins=settings.allowed_origins,
        watching=served.get_watching,
        metrics=served.metrics,
    )
    bots = BotChannels(served, metrics=served.metrics)
    token = settings.metrics_token
    served.events.add_listener(channels)
    served.decisions.add_listener(channels)
    served.decisions.add_listener(bots)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        """Start the server, and serve; then close the sockets and shut it down."""
        try:
            await start_application(served)
            yield
        finally:
            channels.close()
            bots.close()
            await shutdown_application(served)

    app = create_api(
        served,
        session_cookie=SessionCookie(secure=settings.cookie_secure),
        random_bot_id=RANDOM_BOT_ID,
        allowed_origins=settings.allowed_origins,
        channels=channels,
        bots=bots,
        arena=served,
        lifespan=lifespan,
        database_probe=database_probe(served.database),
        correlation_ids=RandomIdSource().new_correlation_id,
        metrics=served.metrics,
        exposition=served.exposition if settings.metrics_enabled else None,
        metrics_token=None if token is None else token.get_secret_value(),
    )
    if settings.static_dir is not None:
        try:
            mount_single_page_app(app, settings.static_dir)
        except ValueError as error:
            msg = f"BG_STATIC_DIR: {error}"
            raise SettingsError(msg) from error
    return app
