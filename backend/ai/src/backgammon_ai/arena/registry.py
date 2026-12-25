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

The names ``human``, ``roundrobin`` and ``ratings`` are reserved: on the command line
``human`` seats a person at the terminal instead of a bot, ``roundrobin`` starts the
round-robin command and ``ratings`` the command that rates a round-robin's matches.

The Claude bot, ``claude``, is registered only when the ``llm`` extra is installed
(BG-34): its package, :mod:`backgammon_ai.llm`, is imported when the bot is built, so
the arena runs without the Anthropic SDK, and loads it only when ``claude`` plays.

The TD bots, ``td-0ply``, ``td-1ply`` and ``td-2ply`` (BG-56), play the n-ply search on
the committed champion. Their package, :mod:`backgammon_ai.td`, imports numpy, so it is
imported when one is built, and the arena's other bots never pay for it (PY614); the
champion is loaded once per process, however many times a bot is built. They decide
the doubling cube by the cube strategy (BG-58); ``td-0ply-baseline`` and
``td-1ply-baseline`` play the same moves with the baseline rule of the other bots, to
measure it against.
"""

import asyncio
import importlib.util
import os
import random
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from backgammon_ai.agent import Agent
from backgammon_ai.arena.errors import UnknownBotError
from backgammon_ai.arena.seats import AgentSeat, PolicySeat, Seat
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.evaluators import HeuristicEvaluator
from backgammon_ai.policies import HeuristicPolicy, PubEvalPolicy, RandomPolicy
from backgammon_ai.policy import Policy
from backgammon_ai.search import DEFAULT_TOP_K, SearchPolicy

__all__ = [
    "HUMAN",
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

RATINGS: Final = "ratings"
"""The command that rates the matches of a round-robin; no bot may take its name."""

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
    """

    name: str
    summary: str
    build: Callable[[random.Random], Agent]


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
    if _NAME.fullmatch(name) is None:
        msg = (
            "a bot's name is a lower-case word of letters, digits and hyphens that "
            f"starts with a letter, such as random; not {name!r}"
        )
        raise InvalidConfigurationError(msg)


def bot_seat(bot: Bot, *, source: random.Random, runner: asyncio.Runner) -> Seat:
    """Build ``bot`` from ``source`` and return its seat.

    :param bot: The bot to seat.
    :param source: The seeded random source the bot is built from.
    :param runner: The runner on whose loop an agent decides; a policy never uses it.
    :return: A :class:`~backgammon_ai.arena.seats.PolicySeat` for a policy bot, an
        :class:`~backgammon_ai.arena.seats.AgentSeat` for an agent bot.
    """
    if isinstance(bot, PolicyBot):
        return PolicySeat(bot.build(source))
    return AgentSeat(bot.build(source), runner)


def _claude_bots() -> tuple[AgentBot, ...]:
    """Return the Claude bot when the ``llm`` extra is installed, else no bot.

    Finding the Anthropic SDK does not import it: :func:`_build_claude` does, when
    the bot is built.
    """
    installed = importlib.util.find_spec("anthropic") is not None
    summary = "Asks Claude to choose each play (needs BG_ANTHROPIC_API_KEY)."
    claude = AgentBot(name="claude", summary=summary, build=_build_claude)
    return (claude,) if installed else ()


def _build_claude(_source: random.Random) -> Agent:
    """Build the Claude agent from the environment, or say why it cannot play.

    The arena refuses an unavailable Claude rather than let the heuristic bot play
    under its name: a measurement must measure Claude.

    :raises InvalidConfigurationError: If no API key is set, or the kill switch is
        on; the message names the variable.
    """
    from backgammon_ai.llm import (  # noqa: PLC0415 - the optional llm extra
        Availability,
        claude_agent_from_environ,
    )

    agent = claude_agent_from_environ(os.environ)
    match agent.availability:
        case Availability.NO_API_KEY:
            msg = "the claude bot needs an Anthropic API key: set BG_ANTHROPIC_API_KEY"
            raise InvalidConfigurationError(msg)
        case Availability.SWITCHED_OFF:
            msg = "the claude bot is switched off: BG_CLAUDE_KILL_SWITCH is on"
            raise InvalidConfigurationError(msg)
        case _:
            return agent


def _build_td(plies: int, top_k: int, *, baseline: bool = False) -> Policy:
    """Build the TD bot that searches ``plies`` plies, or say why it cannot play.

    :param baseline: Whether the bot keeps the baseline cube rule instead of the cube
        strategy.
    :raises InvalidConfigurationError: If the committed champion cannot be loaded;
        the message names the file that is wrong.
    """
    from backgammon_ai.td import (  # noqa: PLC0415 - numpy, for the TD bots only
        ModelFileError,
        td_policy,
    )

    try:
        if baseline:
            return td_policy(plies, top_k=top_k, cube_strategy=None)
        return td_policy(plies, top_k=top_k)
    except ModelFileError as error:
        msg = (
            f"the td bots need the committed champion, which cannot be loaded: {error}"
        )
        raise InvalidConfigurationError(msg) from error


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
        *_claude_bots(),
    )
)
"""The built-in bots: the random bot, the heuristic bot (BG-32), PubEval (BG-33), the
search bots on the heuristic evaluator at 0 and 1 ply (BG-47) and at 2 plies with a
top-4 filter (BG-48), the same search on the committed TD champion at 0, 1 and 2 plies
(BG-56), which decide the cube by the cube strategy, two of them again with the
baseline cube rule (BG-58), and the Claude bot (BG-34) when the ``llm`` extra is
installed. The search bots search a fixed depth, so a seed always gives the same
games."""
