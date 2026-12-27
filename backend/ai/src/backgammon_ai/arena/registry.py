"""The bots the arena knows, by name: the extension point for new bots.

A bot is registered once, with a name to type on the command line, a one-line
summary for ``--help``, and a ``build`` function that makes it from a seeded random
source:

- a :class:`PolicyBot` builds a :class:`~backgammon_ai.policy.Policy`, which the
  arena calls in-process;
- an :class:`AgentBot` builds an :class:`~backgammon_ai.agent.Agent`, which the arena
  runs on an event loop shared by the whole run.

:data:`REGISTRY` lists the built-in bots. Adding one is a new entry in it: nothing in
the arena's loop changes. A bot that ignores randomness ignores its source::

    PolicyBot(name="heuristic", summary="...", build=lambda _: HeuristicPolicy())

The names ``human``, ``roundrobin``, ``ratings`` and ``llm-report`` are reserved: on the
command line ``human`` seats a person at the terminal instead of a bot, ``roundrobin``
starts the round-robin command, ``ratings`` the command that rates a round-robin's
matches and ``llm-report`` the one that reports a recorded tournament (BG-83).

The LLM bots (BG-34, BG-82) are registered only when the ``llm`` extra's SDKs are
installed: ``claude``, one bot for each Claude model (``claude-opus-5-5``,
``claude-sonnet-5-5``, ``claude-haiku-5-5``, ``claude-fable-5-2``), ``chatgpt`` and one
bot for each GPT model (``gpt-6-3-astra``, ``gpt-6-luna``); see
:mod:`~backgammon_ai.arena.llm_bots`. Their package, :mod:`backgammon_ai.llm`, is
imported when one is built, so the arena runs without the SDKs, and loads them only
when an LLM bot plays.

The TD bots, ``td-0ply``, ``td-1ply`` and ``td-2ply`` (BG-56), play the n-ply search on
the committed champion. Their package, :mod:`backgammon_ai.td`, imports numpy, so it is
imported when one is built, and the arena's other bots never pay for it (PY614); the
champion is loaded once per process, however many times a bot is built. They decide
the doubling cube by the cube strategy (BG-58); ``td-0ply-baseline`` and
``td-1ply-baseline`` play the same moves with the baseline rule of the other bots, to
measure it against.

Every named TD model (BG-87; ADR-019) adds three bots, ``<name>-0ply``, ``<name>-1ply``
and ``<name>-2ply``, as long as its folder holds a manifest: ``td-raw-80-0ply`` is
``td-0ply`` under the family's name, and ``td-expert-80-1ply`` is the search on the
expert network of 80 hidden units, once that model is committed. They come after the
``td-*`` bots above, which are unchanged, and before the LLM bots. Their names come
from :mod:`backgammon_ai.model_names`, which reads no model and imports no numpy.
"""

import asyncio
import random
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import partial
from types import MappingProxyType
from typing import Final

from backgammon_ai.agent import Agent
from backgammon_ai.arena.errors import UnknownBotError
from backgammon_ai.arena.instruments import Instruments
from backgammon_ai.arena.llm_bots import SPECS, build_agent, installed
from backgammon_ai.arena.seats import AgentSeat, PolicySeat, Seat
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.evaluators import HeuristicEvaluator
from backgammon_ai.model_names import (
    PLIES,
    bot_name,
    display_name,
    installed_models,
    model_folder,
)
from backgammon_ai.policies import HeuristicPolicy, PubEvalPolicy, RandomPolicy
from backgammon_ai.policy import Policy
from backgammon_ai.search import DEFAULT_TOP_K, SearchPolicy

__all__ = [
    "HUMAN",
    "LLM_REPORT",
    "RATINGS",
    "REGISTRY",
    "ROUND_ROBIN",
    "AgentBot",
    "Bot",
    "PolicyBot",
    "Registry",
    "bot_seat",
]

HUMAN: Final = "human"
"""The contender name that seats a person at the terminal; no bot may take it."""

ROUND_ROBIN: Final = "roundrobin"
"""The command that plays every pair of several bots; no bot may take its name."""

LLM_REPORT: Final = "llm-report"
"""The command that reports a recorded tournament of LLM bots; no bot may take its
name (BG-83)."""

RATINGS: Final = "ratings"
"""The command that rates the matches of a round-robin; no bot may take its name."""

_DEEP: Final = 2
"""The depth of the bots that search with a top-4 filter."""

_DEEP_TOP_K: Final = 4
"""The plays a 2-ply bot searches at each node."""

_NAME: Final = re.compile(r"[a-z][a-z0-9-]*")
"""A bot's name: a lower-case word of letters, digits and hyphens."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicyBot:
    """A bot that computes its decisions: a policy, called in-process.

    :param name: The name to type on the command line.
    :param summary: One line that says how the bot plays, for ``--help``.
    :param build: Makes the policy from a seeded random source, once per run.
    """

    name: str
    summary: str
    build: Callable[[random.Random], Policy]


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentBot:
    """A bot that waits for its decisions, such as one that asks a remote model.

    :param name: The name to type on the command line.
    :param summary: One line that says how the bot plays, for ``--help``.
    :param build: Makes the agent from a seeded random source, once per run.
    :param instrumented: Makes the agent from the source and a measured run's
        :class:`~backgammon_ai.arena.instruments.Instruments`, which it reports its
        calls to and is charged by; ``None`` for a bot that makes no billed call.
    """

    name: str
    summary: str
    build: Callable[[random.Random], Agent]
    instrumented: Callable[[random.Random, Instruments], Agent] | None = None


type Bot = PolicyBot | AgentBot
"""A registered bot: a policy or an agent."""


class Registry:
    """The bots the arena knows, by name, in the order they were registered.

    A registry never changes: :meth:`with_bot` returns a new one.

    :param bots: The bots to register.
    :raises InvalidConfigurationError: If two bots share a name, if a bot takes a
        reserved name (``human``, ``roundrobin`` or ``ratings``), or if a name is not a
        lower-case word of letters, digits and hyphens that starts with a letter.

    >>> REGISTRY.names[:5]
    ('random', 'heuristic', 'pubeval', 'heuristic-0ply', 'heuristic-1ply')
    >>> REGISTRY.get("random").summary
    'Plays a legal play picked at random; never doubles, always takes.'
    """

    __slots__ = ("_bots",)

    def __init__(self, bots: Iterable[Bot]) -> None:
        """Register ``bots``, checking each name."""
        registered: dict[str, Bot] = {}
        for bot in bots:
            _check_name(bot.name)
            if bot.name in registered:
                msg = f"two bots are named {bot.name}: each name is registered once"
                raise InvalidConfigurationError(msg)
            registered[bot.name] = bot
        self._bots = MappingProxyType(registered)

    @property
    def bots(self) -> tuple[Bot, ...]:
        """The registered bots, in order."""
        return tuple(self._bots.values())

    @property
    def names(self) -> tuple[str, ...]:
        """The registered bots' names, in order."""
        return tuple(self._bots)

    def get(self, name: str) -> Bot:
        """Return the bot registered as ``name``.

        :param name: The bot's name.
        :raises UnknownBotError: If no bot has that name; the message lists the
            names that are registered.
        """
        bot = self._bots.get(name)
        if bot is None:
            names = ", ".join(self.names) or "no bot is registered"
            msg = f"no bot is named {name!r}: choose from {names}"
            raise UnknownBotError(msg)
        return bot

    def with_bot(self, bot: Bot) -> "Registry":
        """Return a registry with the same bots, then ``bot``.

        :param bot: The bot to add.
        :raises InvalidConfigurationError: If its name is taken, reserved or
            malformed.
        """
        return Registry((*self.bots, bot))


def _check_name(name: str) -> None:
    """Raise :class:`InvalidConfigurationError` unless ``name`` can name a bot."""
    if name == HUMAN:
        msg = f"{HUMAN} is reserved for a person at the terminal: no bot may take it"
        raise InvalidConfigurationError(msg)
    if name == ROUND_ROBIN:
        msg = f"{ROUND_ROBIN} is the round-robin command: no bot may take its name"
        raise InvalidConfigurationError(msg)
    if name == RATINGS:
        msg = f"{RATINGS} is the ratings command: no bot may take its name"
        raise InvalidConfigurationError(msg)
    if name == LLM_REPORT:
        msg = f"{LLM_REPORT} is the tournament report command: no bot may take its name"
        raise InvalidConfigurationError(msg)
    if _NAME.fullmatch(name) is None:
        msg = (
            "a bot's name is a lower-case word of letters, digits and hyphens that "
            f"starts with a letter, such as random; not {name!r}"
        )
        raise InvalidConfigurationError(msg)


def bot_seat(
    bot: Bot,
    *,
    source: random.Random,
    runner: asyncio.Runner,
    instruments: Instruments | None = None,
) -> Seat:
    """Build ``bot`` from ``source`` and return its seat.

    :param bot: The bot to seat.
    :param source: The seeded random source the bot is built from.
    :param runner: The runner on whose loop an agent decides; a policy never uses it.
    :param instruments: The collector and ledger of a measured run; an agent bot that
        takes them is built with them, and any other bot ignores them.
    :return: A :class:`~backgammon_ai.arena.seats.PolicySeat` for a policy bot, an
        :class:`~backgammon_ai.arena.seats.AgentSeat` for an agent bot.
    """
    if isinstance(bot, PolicyBot):
        return PolicySeat(bot.build(source))
    if instruments is not None and bot.instrumented is not None:
        return AgentSeat(bot.instrumented(source, instruments), runner)
    return AgentSeat(bot.build(source), runner)


def _llm_bots() -> tuple[AgentBot, ...]:
    """Return the LLM bots whose SDK is installed: none without the ``llm`` extra."""
    return tuple(
        AgentBot(
            name=spec.name,
            summary=spec.summary,
            build=partial(build_agent, spec),
            instrumented=partial(build_agent, spec),
        )
        for spec in SPECS
        if installed(spec)
    )


def _build_td(
    plies: int, top_k: int, *, baseline: bool = False, model: str | None = None
) -> Policy:
    """Build the TD bot that searches ``plies`` plies, or say why it cannot play.

    :param baseline: Whether the bot keeps the baseline cube rule instead of the cube
        strategy.
    :param model: The name of the named model to play on; the champion when omitted.
    :raises InvalidConfigurationError: If the committed champion, or the named model,
        cannot be loaded; the message names the file that is wrong.
    """
    from backgammon_ai.td import (  # noqa: PLC0415 - numpy, for the TD bots only
        ModelFileError,
        td_policy,
    )

    folder = None if model is None else model_folder(model)
    try:
        if baseline:
            return td_policy(plies, top_k=top_k, cube_strategy=None, folder=folder)
        return td_policy(plies, top_k=top_k, folder=folder)
    except ModelFileError as error:
        what = "the committed champion" if model is None else f"the model {model}"
        msg = f"the td bots need {what}, which cannot be loaded: {error}"
        raise InvalidConfigurationError(msg) from error


def _model_bots() -> tuple[PolicyBot, ...]:
    """Return three bots, at 0, 1 and 2 plies, for each named TD model that exists."""
    return tuple(
        PolicyBot(
            name=bot_name(name, plies),
            summary=(
                f"{display_name(name, plies)}: the search at {plies} "
                f"{'ply' if plies == 1 else 'plies'} on the {name} network"
                + (", with a top-4 filter" if plies == _DEEP else "")
                + "; doubles by Janowski's model and match equity."
            ),
            build=partial(_build_model_bot, name, plies),
        )
        for name in installed_models()
        for plies in PLIES
    )


def _build_model_bot(name: str, plies: int, _source: random.Random) -> Policy:
    """Build the bot that searches ``plies`` plies on the named model ``name``."""
    return _build_td(
        plies, _DEEP_TOP_K if plies == _DEEP else DEFAULT_TOP_K, model=name
    )


REGISTRY: Final = Registry(
    (
        PolicyBot(
            name="random",
            summary="Plays a legal play picked at random; never doubles, always takes.",
            build=RandomPolicy,
        ),
        PolicyBot(
            name="heuristic",
            summary=(
                "Plays the play a hand-written evaluation scores best; doubles only "
                "in races."
            ),
            build=lambda _source: HeuristicPolicy(),
        ),
        PolicyBot(
            name="pubeval",
            summary=(
                "Plays the play that Tesauro's PubEval scores best; doubles only in "
                "races."
            ),
            build=lambda _source: PubEvalPolicy(),
        ),
        PolicyBot(
            name="heuristic-0ply",
            summary=(
                "Plays the play the two-sided heuristic evaluator values best: the "
                "search at 0 plies; doubles only in races."
            ),
            build=lambda _source: SearchPolicy(HeuristicEvaluator(), plies=0),
        ),
        PolicyBot(
            name="heuristic-1ply",
            summary=(
                "Looks one roll ahead: averages the opponent's best replies over its "
                "21 rolls, by the heuristic evaluator; doubles only in races."
            ),
            build=lambda _source: SearchPolicy(HeuristicEvaluator(), plies=1),
        ),
        PolicyBot(
            name="heuristic-2ply",
            summary=(
                "Looks two rolls ahead with a top-4 filter, by the heuristic "
                "evaluator; seconds a decision; doubles only in races."
            ),
            build=lambda _source: SearchPolicy(HeuristicEvaluator(), plies=2, top_k=4),
        ),
        PolicyBot(
            name="td-0ply",
            summary=(
                "Plays the play the champion TD-Gammon network values best: the "
                "search at 0 plies; doubles by Janowski's model and match equity."
            ),
            build=lambda _source: _build_td(0, DEFAULT_TOP_K),
        ),
        PolicyBot(
            name="td-1ply",
            summary=(
                "Looks one roll ahead on the champion TD-Gammon network, with a top-8 "
                "filter; doubles by Janowski's model and match equity."
            ),
            build=lambda _source: _build_td(1, DEFAULT_TOP_K),
        ),
        PolicyBot(
            name="td-2ply",
            summary=(
                "Looks two rolls ahead on the champion TD-Gammon network, with a "
                "top-4 filter; about a second a decision; doubles as td-1ply."
            ),
            build=lambda _source: _build_td(2, 4),
        ),
        PolicyBot(
            name="td-0ply-baseline",
            summary=(
                "td-0ply with the baseline cube rule: doubles only in races. For "
                "measuring the cube strategy."
            ),
            build=lambda _source: _build_td(0, DEFAULT_TOP_K, baseline=True),
        ),
        PolicyBot(
            name="td-1ply-baseline",
            summary=(
                "td-1ply with the baseline cube rule: doubles only in races. For "
                "measuring the cube strategy."
            ),
            build=lambda _source: _build_td(1, DEFAULT_TOP_K, baseline=True),
        ),
        *_model_bots(),
        *_llm_bots(),
    )
)
"""The built-in bots: the random bot, the heuristic bot (BG-32), PubEval (BG-33), the
search bots on the heuristic evaluator at 0 and 1 ply (BG-47) and at 2 plies with a
top-4 filter (BG-48), the same search on the committed TD champion at 0, 1 and 2 plies
(BG-56), which decide the cube by the cube strategy, two of them again with the
baseline cube rule (BG-58), the three bots of each named TD model that exists
(BG-87), and the LLM bots (BG-34, BG-82) when the ``llm`` extra is installed. The
search bots search a fixed depth, so a seed always gives the same games."""
