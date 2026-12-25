"""The LLM agents' settings, and the environment variables they come from.

Four variables, with the server's ``BG_`` prefix, configure each LLM opponent; none
is required, and an unset or empty one takes its default. The Claude opponent's:

- ``BG_ANTHROPIC_API_KEY``: the API key. It is not a setting: only the code that builds
  the client reads it (:mod:`backgammon_ai.llm.environment`), and without it the agent
  is unavailable;
- ``BG_CLAUDE_MODEL``: the model, :data:`DEFAULT_MODEL` by default;
- ``BG_CLAUDE_DIFFICULTY``: ``easy``, ``medium`` (the default) or ``hard``, which set
  the effort Claude puts into each play (:class:`Difficulty`);
- ``BG_CLAUDE_KILL_SWITCH``: ``true`` turns the Claude opponent off, even with a key.

The ChatGPT opponent's (BG-82) are ``BG_OPENAI_API_KEY``, ``BG_OPENAI_MODEL`` (by
default :data:`OPENAI_DEFAULT_MODEL`), ``BG_OPENAI_DIFFICULTY`` (which sets the
reasoning effort) and ``BG_OPENAI_KILL_SWITCH``; :class:`OpenAISettings` reads them,
and :class:`LlmSettings` is what the agent needs of either.

Each call's output is capped at :data:`MAX_TOKENS`, its thinking included.

>>> settings = ClaudeSettings.from_environ({"BG_CLAUDE_DIFFICULTY": "hard"})
>>> settings.model, settings.effort, settings.kill_switch
('claude-opus-5-5', 'high', False)
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Final, Literal, Self

from backgammon_ai.errors import InvalidConfigurationError

__all__ = [
    "API_KEY_VARIABLE",
    "DEFAULT_MODEL",
    "DIFFICULTY_VARIABLE",
    "KILL_SWITCH_VARIABLE",
    "MAX_TOKENS",
    "MODEL_VARIABLE",
    "OPENAI_API_KEY_VARIABLE",
    "OPENAI_DEFAULT_MODEL",
    "OPENAI_DIFFICULTY_VARIABLE",
    "OPENAI_KILL_SWITCH_VARIABLE",
    "OPENAI_MODEL_VARIABLE",
    "ClaudeSettings",
    "Difficulty",
    "Effort",
    "LlmSettings",
    "OpenAISettings",
]

type Effort = Literal["low", "medium", "high"]
"""How much effort a model puts into an answer: the Messages API's
``output_config.effort`` for Claude and the Responses API's ``reasoning.effort`` for
ChatGPT, from ``low`` to ``high``."""

DEFAULT_MODEL: Final = "claude-opus-5-5"
"""The model asked unless the settings name another: Claude Opus 5.5."""

MAX_TOKENS: Final = 8_000
"""The most tokens one call may write, its thinking included: room for thinking at
``high`` effort, and a bound on each call's output cost."""

API_KEY_VARIABLE: Final = "BG_ANTHROPIC_API_KEY"
"""The variable that holds the API key; without it the Claude opponent is
unavailable."""

MODEL_VARIABLE: Final = "BG_CLAUDE_MODEL"
"""The variable that names the model."""

DIFFICULTY_VARIABLE: Final = "BG_CLAUDE_DIFFICULTY"
"""The variable that sets the difficulty: ``easy``, ``medium`` or ``hard``."""

KILL_SWITCH_VARIABLE: Final = "BG_CLAUDE_KILL_SWITCH"
"""The variable that turns the Claude opponent off: ``true`` or ``false``."""

OPENAI_DEFAULT_MODEL: Final = "gpt-6.3-astra"
"""The ChatGPT model asked unless the settings name another: OpenAI's flagship."""

OPENAI_API_KEY_VARIABLE: Final = "BG_OPENAI_API_KEY"
"""The variable that holds OpenAI's API key; without it the ChatGPT opponent is
unavailable."""

OPENAI_MODEL_VARIABLE: Final = "BG_OPENAI_MODEL"
"""The variable that names the ChatGPT model."""

OPENAI_DIFFICULTY_VARIABLE: Final = "BG_OPENAI_DIFFICULTY"
"""The variable that sets the ChatGPT opponent's difficulty."""

OPENAI_KILL_SWITCH_VARIABLE: Final = "BG_OPENAI_KILL_SWITCH"
"""The variable that turns the ChatGPT opponent off."""


class Difficulty(Enum):
    """How hard the Claude opponent plays: the effort it puts into each play.

    >>> Difficulty.HARD.effort
    'high'
    """

    EASY = "easy"
    """Effort ``low``: short thinking, the cheapest and fastest plays."""

    MEDIUM = "medium"
    """Effort ``medium``: Claude Opus 5.5's own default, sent all the same."""

    HARD = "hard"
    """Effort ``high``: the longest thinking that fits the call's timeout."""

    @property
    def effort(self) -> Effort:
        """The effort sent with every call at this difficulty."""
        return _EFFORTS[self]


_EFFORTS: Final[Mapping[Difficulty, Effort]] = MappingProxyType(
    {Difficulty.EASY: "low", Difficulty.MEDIUM: "medium", Difficulty.HARD: "high"}
)

_MODEL: Final = re.compile(r"\S+")
"""A model id: one word, without spaces."""

_TRUE: Final = frozenset({"true", "1", "yes", "on"})
_FALSE: Final = frozenset({"false", "0", "no", "off"})
"""The words a boolean variable may hold, in any case, as the server's settings."""


@dataclass(frozen=True, slots=True, kw_only=True)
class LlmSettings:
    """What an LLM opponent asks for, and whether it may ask at all.

    :param model: The model asked, such as :data:`DEFAULT_MODEL`. It must support
        effort and structured outputs, as every current model of both providers does.
    :param difficulty: How hard it plays; it sets the effort of every call.
    :param kill_switch: Whether the operator has turned the opponent off: the agent
        is then unavailable, and its fallback plays.
    :param max_tokens: The most tokens one call may write, its thinking included.
    :raises InvalidConfigurationError: If the model is empty or holds a space, or the
        cap is below 1.
    """

    model: str
    difficulty: Difficulty = Difficulty.MEDIUM
    kill_switch: bool = False
    max_tokens: int = MAX_TOKENS

    def __post_init__(self) -> None:
        """Refuse a model id that cannot be one, and a cap below one token."""
        if _MODEL.fullmatch(self.model) is None:
            msg = (
                "a model is a model id without spaces, such as "
                f"{DEFAULT_MODEL} or {OPENAI_DEFAULT_MODEL}; not {self.model!r}"
            )
            raise InvalidConfigurationError(msg)
        if self.max_tokens < 1:
            msg = f"a call's output cap is at least 1 token, not {self.max_tokens}"
            raise InvalidConfigurationError(msg)

    @property
    def effort(self) -> Effort:
        """The effort of every call: the difficulty's."""
        return self.difficulty.effort

    @classmethod
    def _read(
        cls,
        environ: Mapping[str, str],
        *,
        model: str,
        difficulty: str,
        kill_switch: str,
        default_model: str,
    ) -> Self:
        """Read the settings from the three variables named; see ``from_environ``."""
        chosen = _value(environ, model)
        level = _value(environ, difficulty)
        switch = _value(environ, kill_switch)
        return cls(
            model=default_model if chosen is None else _model(chosen, model),
            difficulty=(
                Difficulty.MEDIUM if level is None else _difficulty(level, difficulty)
            ),
            kill_switch=False if switch is None else _switched_off(switch, kill_switch),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaudeSettings(LlmSettings):
    """The Claude opponent's settings: :class:`LlmSettings` with Claude's default model.

    >>> ClaudeSettings().model
    'claude-opus-5-5'
    """

    model: str = DEFAULT_MODEL

    @classmethod
    def from_environ(cls, environ: Mapping[str, str]) -> Self:
        """Read the settings from environment variables.

        :param environ: The variables, such as :data:`os.environ`. Only
            ``BG_CLAUDE_MODEL``, ``BG_CLAUDE_DIFFICULTY`` and ``BG_CLAUDE_KILL_SWITCH``
            are read, with their surrounding spaces ignored; an unset or empty one
            takes its default. The API key is not read here.
        :return: The settings, with the default output cap.
        :raises InvalidConfigurationError: If a value is not valid; the message names
            the variable.
        """
        return cls._read(
            environ,
            model=MODEL_VARIABLE,
            difficulty=DIFFICULTY_VARIABLE,
            kill_switch=KILL_SWITCH_VARIABLE,
            default_model=DEFAULT_MODEL,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenAISettings(LlmSettings):
    """The ChatGPT opponent's settings: :class:`LlmSettings` with OpenAI's flagship.

    >>> OpenAISettings.from_environ({"BG_OPENAI_DIFFICULTY": "easy"}).effort
    'low'
    """

    model: str = OPENAI_DEFAULT_MODEL

    @classmethod
    def from_environ(cls, environ: Mapping[str, str]) -> Self:
        """Read the settings from environment variables.

        :param environ: The variables, such as :data:`os.environ`. Only
            ``BG_OPENAI_MODEL``, ``BG_OPENAI_DIFFICULTY`` and ``BG_OPENAI_KILL_SWITCH``
            are read, as Claude's are; the API key is not read here.
        :return: The settings, with the default output cap.
        :raises InvalidConfigurationError: If a value is not valid; the message names
            the variable.
        """
        return cls._read(
            environ,
            model=OPENAI_MODEL_VARIABLE,
            difficulty=OPENAI_DIFFICULTY_VARIABLE,
            kill_switch=OPENAI_KILL_SWITCH_VARIABLE,
            default_model=OPENAI_DEFAULT_MODEL,
        )


def _value(environ: Mapping[str, str], name: str) -> str | None:
    """Return the variable's value without its surrounding spaces; ``None`` if empty."""
    return environ.get(name, "").strip() or None


def _model(text: str, variable: str) -> str:
    """Read a model variable: one word."""
    if _MODEL.fullmatch(text) is None:
        msg = (
            f"{variable} is a model id without spaces, such as {DEFAULT_MODEL} or "
            f"{OPENAI_DEFAULT_MODEL}; not {text!r}"
        )
        raise InvalidConfigurationError(msg)
    return text


def _difficulty(text: str, variable: str) -> Difficulty:
    """Read a difficulty variable, in any case."""
    try:
        return Difficulty(text.lower())
    except ValueError:
        *first, last = (difficulty.value for difficulty in Difficulty)
        msg = f"{variable} is {', '.join(first)} or {last}, not {text!r}"
        raise InvalidConfigurationError(msg) from None


def _switched_off(text: str, variable: str) -> bool:
    """Read a kill-switch variable as the server reads its booleans."""
    word = text.lower()
    if word in _TRUE:
        return True
    if word in _FALSE:
        return False
    msg = (
        f"{variable} is true or false (or 1 and 0, yes and no, on and off), not "
        f"{text!r}"
    )
    raise InvalidConfigurationError(msg)
