"""The arena's LLM bots: one for each model, built from the environment (BG-34, BG-82).

This is the only arena module that imports :mod:`backgammon_ai.llm`, and so the only
one that needs the ``llm`` extra: the registry reads :data:`SPECS` and calls
:func:`build_agent`, which imports the package when a bot is built, so the arena runs
without the SDKs and loads them only when an LLM bot plays.

Each bot is one model of one provider, named as the model with hyphens for dots
(``gpt-6-3-astra`` asks ``gpt-6.3-astra``). Two generic bots take their model from
the environment instead: ``claude`` from ``BG_CLAUDE_MODEL`` and ``chatgpt`` from
``BG_OPENAI_MODEL``. Every bot takes its difficulty and kill switch from its provider's
variables, and its key from ``BG_ANTHROPIC_API_KEY`` or ``BG_OPENAI_API_KEY``.

A bot is refused rather than seated badly, because a measurement must measure the model
it names: with no key, with its kill switch on, or with no price for its model in
:mod:`backgammon_ai.llm.pricing`, since a run could not count what it spends.

Built with :class:`~backgammon_ai.arena.instruments.Instruments`, a bot reports every
call to the run's collector, charges it to the ledger, and asks the ledger's gate
before making one.
"""

import importlib.util
import os
import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Literal

from backgammon_ai.agent import Agent
from backgammon_ai.arena.instruments import Instruments
from backgammon_ai.arena.llm_aids import ADVISOR_DEFAULT, advisor_named, bank_at
from backgammon_ai.arena.recording import CallRecord, CorpusRef
from backgammon_ai.errors import InvalidConfigurationError

if TYPE_CHECKING:
    from backgammon_ai.llm import LlmCall

__all__ = ["SPECS", "LlmBotSpec", "build_agent", "installed", "strategy_corpus_ref"]


@dataclass(frozen=True, slots=True, kw_only=True)
class LlmBotSpec:
    """One LLM bot: a provider, and a model or where to read it from.

    :param name: The name to type on the command line.
    :param provider: ``claude`` or ``openai``.
    :param model: The model asked, or ``None`` to read it from the provider's model
        variable.
    :param summary: One line that says how the bot plays, for ``--help``.
    """

    name: str
    provider: Literal["claude", "openai"]
    model: str | None
    summary: str


SPECS: Final = (
    LlmBotSpec(
        name="claude",
        provider="claude",
        model=None,
        summary="Asks Claude to choose each play (needs BG_ANTHROPIC_API_KEY).",
    ),
    LlmBotSpec(
        name="claude-opus-5-5",
        provider="claude",
        model="claude-opus-5-5",
        summary="Asks Claude Opus 5.5 for each play (needs BG_ANTHROPIC_API_KEY).",
    ),
    LlmBotSpec(
        name="claude-sonnet-5-5",
        provider="claude",
        model="claude-sonnet-5-5",
        summary="Asks Claude Sonnet 5.5 for each play (needs BG_ANTHROPIC_API_KEY).",
    ),
    LlmBotSpec(
        name="claude-haiku-5-5",
        provider="claude",
        model="claude-haiku-5-5",
        summary="Asks Claude Haiku 5.5, the small one, for each play "
        "(needs BG_ANTHROPIC_API_KEY).",
    ),
    LlmBotSpec(
        name="claude-fable-5-2",
        provider="claude",
        model="claude-fable-5-2",
        summary="Asks Claude Fable 5.2, the dearest, for each play "
        "(needs BG_ANTHROPIC_API_KEY).",
    ),
    LlmBotSpec(
        name="chatgpt",
        provider="openai",
        model=None,
        summary="Asks ChatGPT to choose each play (needs BG_OPENAI_API_KEY).",
    ),
    LlmBotSpec(
        name="gpt-6-3-astra",
        provider="openai",
        model="gpt-6.3-astra",
        summary="Asks GPT-6.3 Astra, OpenAI's flagship, for each play "
        "(needs BG_OPENAI_API_KEY).",
    ),
    LlmBotSpec(
        name="gpt-6-luna",
        provider="openai",
        model="gpt-6-luna",
        summary="Asks GPT-6 Luna, OpenAI's small model, for each play "
        "(needs BG_OPENAI_API_KEY).",
    ),
)
"""The LLM bots, in the order the registry lists them."""

_PACKAGES: Final = {"claude": "anthropic", "openai": "openai"}
"""The SDK package each provider's bots need."""


def installed(spec: LlmBotSpec) -> bool:
    """Whether the SDK the bot needs is installed.

    Finding the package does not import it: :func:`build_agent` does, when the bot is
    built.
    """
    return importlib.util.find_spec(_PACKAGES[spec.provider]) is not None


def build_agent(
    spec: LlmBotSpec,
    _source: random.Random,
    instruments: Instruments | None = None,
    *,
    environ: Mapping[str, str] | None = None,
) -> Agent:
    """Build the bot's agent from the environment, or say why it cannot play.

    :param spec: The bot.
    :param _source: The seeded source the arena builds every bot from; an LLM bot
        ignores it, since a model cannot repeat from a seed.
    :param instruments: The run's collector and ledger, for a measured run.
    :param environ: The variables; the process environment by default.
    :return: The agent.
    :raises InvalidConfigurationError: If its key is not set, its kill switch is on,
        its model has no price, or a variable holds an invalid value; the message
        names the variable or the model.
    """
    from backgammon_ai import llm  # noqa: PLC0415 - the optional llm extra

    variables = os.environ if environ is None else environ
    claude = spec.provider == "claude"
    settings = (
        llm.ClaudeSettings.from_environ(variables)
        if claude
        else llm.OpenAISettings.from_environ(variables)
    )
    model = spec.model or settings.model
    try:
        llm.price_of(model)
    except llm.UnknownPriceError as error:
        msg = f"the {spec.name} bot cannot run: {error}"
        raise InvalidConfigurationError(msg) from error
    strategy = llm.parse_strategy(
        "none" if instruments is None else instruments.strategy
    )
    source = None if instruments is None else instruments.strategy_corpus
    corpus = None if source is None or strategy != "rag" else Path(source.path)
    advisor = (
        advisor_named(ADVISOR_DEFAULT if source is None else source.path)
        if strategy in {"advice", "explain"}
        else None
    )
    examples = (
        bank_at(source.path) if source is not None and strategy == "examples" else None
    )
    on_call = None if instruments is None else _recorder(instruments)
    before_call = (
        None
        if instruments is None or instruments.ledger is None
        else (instruments.ledger.gate)
    )
    agent = (
        llm.claude_agent_from_environ(
            variables,
            on_call=on_call,
            before_call=before_call,
            model=spec.model,
            strategy=strategy,
            strategy_corpus=corpus,
            advisor=advisor,
            examples=examples,
        )
        if claude
        else llm.openai_agent_from_environ(
            variables,
            on_call=on_call,
            before_call=before_call,
            model=spec.model,
            strategy=strategy,
            strategy_corpus=corpus,
            advisor=advisor,
            examples=examples,
        )
    )
    key, switch = (
        ("BG_ANTHROPIC_API_KEY", "BG_CLAUDE_KILL_SWITCH")
        if claude
        else ("BG_OPENAI_API_KEY", "BG_OPENAI_KILL_SWITCH")
    )
    match agent.availability:
        case llm.Availability.NO_API_KEY:
            provider = "an Anthropic" if claude else "an OpenAI"
            msg = f"the {spec.name} bot needs {provider} API key: set {key}"
            raise InvalidConfigurationError(msg)
        case llm.Availability.SWITCHED_OFF:
            msg = f"the {spec.name} bot is switched off: {switch} is on"
            raise InvalidConfigurationError(msg)
        case _:
            return agent


def strategy_corpus_ref(
    path: str | None,
    strategy: str,
    *,
    advisor: str | None = None,
    bank: str | None = None,
) -> CorpusRef | None:
    """Check what a run's strategy reads, and name it for the records (BG-90, BG-91).

    The source is loaded once here, so that a wrong one stops the run before any
    call, and its label and digest are what a record's header will say: a corpus
    (``--strategy-corpus``, for ``rag``), an advisor (``--advisor``, for ``advice``
    and ``explain``; :data:`~backgammon_ai.arena.llm_aids.ADVISOR_DEFAULT` unless
    told), or a bank of solved positions (``--examples-bank``, which ``examples``
    needs). A record names an advisor by its bot's name and a hash of its model's
    manifest, and a bank by its file's name and a hash of it.

    :param path: The folder named by ``--strategy-corpus``, if any.
    :param strategy: The run's ``--strategy``.
    :param advisor: The bot named by ``--advisor``, if any.
    :param bank: The file named by ``--examples-bank``, if any.
    :return: The source; ``None`` for a strategy that reads none.
    :raises InvalidConfigurationError: If a source is given to a strategy that does
        not read it, ``examples`` has no bank, the source cannot be loaded, or the
        ``llm`` extra is not installed.
    """
    if path is not None and strategy != "rag":
        msg = "--strategy-corpus goes with --strategy rag"
        raise InvalidConfigurationError(msg)
    if advisor is not None and strategy not in {"advice", "explain"}:
        msg = "--advisor goes with --strategy advice or explain"
        raise InvalidConfigurationError(msg)
    if bank is not None and strategy != "examples":
        msg = "--examples-bank goes with --strategy examples"
        raise InvalidConfigurationError(msg)
    if strategy in {"advice", "explain"}:
        engine = advisor_named(advisor or ADVISOR_DEFAULT)
        return CorpusRef(path=engine.name, label=engine.name, digest=engine.digest)
    if strategy == "examples":
        if bank is None:
            msg = "--strategy examples needs --examples-bank"
            raise InvalidConfigurationError(msg)
        solved = bank_at(bank)
        return CorpusRef(path=bank, label=solved.label, digest=solved.digest)
    if path is None:
        return None
    from backgammon_ai import llm  # noqa: PLC0415 - the optional llm extra

    try:
        corpus = llm.load_external_corpus(Path(path))
    except llm.LlmError as error:
        raise InvalidConfigurationError(str(error)) from error
    return CorpusRef(path=path, label=corpus.label, digest=corpus.digest)


def _recorder(instruments: Instruments) -> Callable[["LlmCall"], None]:
    """Return the agent's ``on_call``: charge the call, then hold it for the tape."""
    ledger = instruments.ledger

    def on_call(call: "LlmCall") -> None:
        usage = call.usage
        spent = None if ledger is None else ledger.charge(call.cost_usd or 0.0)
        instruments.collector.add(
            CallRecord(
                model=call.model,
                effort=call.effort,
                latency=call.latency,
                input_tokens=0 if usage is None else usage.input_tokens,
                output_tokens=0 if usage is None else usage.output_tokens,
                cache_write_tokens=0 if usage is None else usage.cache_write_tokens,
                cache_read_tokens=0 if usage is None else usage.cache_read_tokens,
                cost_usd=call.cost_usd,
                spent_usd=spent,
                play_id=None if call.play_id is None else int(call.play_id),
                comment=call.comment,
                fallback=None if call.fallback is None else call.fallback.value,
                requested=call.asked,
            )
        )

    return on_call
