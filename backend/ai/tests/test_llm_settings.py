"""The Claude agent's settings: the model, the difficulty, the kill switch, the cap."""

import dataclasses

import pytest

from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.llm.settings import (
    API_KEY_VARIABLE,
    DEFAULT_MODEL,
    DIFFICULTY_VARIABLE,
    KILL_SWITCH_VARIABLE,
    MAX_TOKENS,
    MODEL_VARIABLE,
    OPENAI_DEFAULT_MODEL,
    ClaudeSettings,
    Difficulty,
    Effort,
    OpenAISettings,
)


def test_the_defaults_are_opus_at_medium_difficulty_switched_on() -> None:
    settings = ClaudeSettings()

    assert settings.model == DEFAULT_MODEL == "claude-opus-5-5"
    assert settings.difficulty is Difficulty.MEDIUM
    assert settings.effort == "medium"
    assert settings.kill_switch is False
    assert settings.max_tokens == MAX_TOKENS == 8_000


@pytest.mark.parametrize(
    ("difficulty", "effort"),
    [
        (Difficulty.EASY, "low"),
        (Difficulty.MEDIUM, "medium"),
        (Difficulty.HARD, "high"),
    ],
)
def test_each_difficulty_maps_to_an_effort(
    difficulty: Difficulty, effort: Effort
) -> None:
    assert difficulty.effort == effort
    assert ClaudeSettings(difficulty=difficulty).effort == effort


def test_the_variables_have_the_servers_prefix() -> None:
    names = [
        API_KEY_VARIABLE,
        MODEL_VARIABLE,
        DIFFICULTY_VARIABLE,
        KILL_SWITCH_VARIABLE,
    ]

    assert names == [
        "BG_ANTHROPIC_API_KEY",
        "BG_CLAUDE_MODEL",
        "BG_CLAUDE_DIFFICULTY",
        "BG_CLAUDE_KILL_SWITCH",
    ]


@pytest.mark.parametrize(
    "environ",
    [
        {},
        {MODEL_VARIABLE: "", DIFFICULTY_VARIABLE: "", KILL_SWITCH_VARIABLE: ""},
        {MODEL_VARIABLE: "  ", DIFFICULTY_VARIABLE: " ", KILL_SWITCH_VARIABLE: "\t"},
        {"BG_ENV": "production", "BG_CLAUDE_OTHER": "ignored"},
    ],
)
def test_unset_and_empty_variables_take_the_defaults(environ: dict[str, str]) -> None:
    assert ClaudeSettings.from_environ(environ) == ClaudeSettings()


def test_the_variables_set_the_model_the_difficulty_and_the_kill_switch() -> None:
    environ = {
        MODEL_VARIABLE: " claude-sonnet-5-5 ",
        DIFFICULTY_VARIABLE: "Hard",
        KILL_SWITCH_VARIABLE: "on",
    }

    settings = ClaudeSettings.from_environ(environ)

    assert settings == ClaudeSettings(
        model="claude-sonnet-5-5", difficulty=Difficulty.HARD, kill_switch=True
    )


@pytest.mark.parametrize(
    ("text", "switched_off"),
    [
        ("true", True),
        ("TRUE", True),
        ("1", True),
        ("yes", True),
        ("On", True),
        ("false", False),
        ("0", False),
        ("no", False),
        ("off", False),
    ],
)
def test_the_kill_switch_reads_the_servers_booleans(
    text: str, switched_off: bool
) -> None:
    settings = ClaudeSettings.from_environ({KILL_SWITCH_VARIABLE: text})

    assert settings.kill_switch is switched_off


@pytest.mark.parametrize(
    ("variable", "value", "message"),
    [
        (DIFFICULTY_VARIABLE, "insane", r"BG_CLAUDE_DIFFICULTY.*easy, medium or hard"),
        (KILL_SWITCH_VARIABLE, "maybe", r"BG_CLAUDE_KILL_SWITCH.*true or false"),
        (MODEL_VARIABLE, "claude opus", r"BG_CLAUDE_MODEL.*'claude opus'"),
    ],
)
def test_an_invalid_value_names_its_variable(
    variable: str, value: str, message: str
) -> None:
    with pytest.raises(InvalidConfigurationError, match=message):
        ClaudeSettings.from_environ({variable: value})


def test_the_key_is_never_part_of_the_settings() -> None:
    environ = {API_KEY_VARIABLE: "a-placeholder-that-is-not-a-key"}

    settings = ClaudeSettings.from_environ(environ)

    assert settings == ClaudeSettings()
    assert "placeholder" not in repr(settings)


@pytest.mark.parametrize("model", ["", "claude opus", " claude-opus-5-5"])
def test_a_model_is_a_word_without_spaces(model: str) -> None:
    with pytest.raises(InvalidConfigurationError, match="model"):
        ClaudeSettings(model=model)


@pytest.mark.parametrize("max_tokens", [0, -1])
def test_the_output_cap_is_at_least_one_token(max_tokens: int) -> None:
    with pytest.raises(InvalidConfigurationError, match="at least 1"):
        ClaudeSettings(max_tokens=max_tokens)


def test_settings_are_frozen_and_slotted() -> None:
    settings = ClaudeSettings()

    with pytest.raises(dataclasses.FrozenInstanceError):
        settings.model = "another"  # type: ignore[misc]
    assert not hasattr(settings, "__dict__")


def test_openai_settings_default_to_the_flagship_at_medium_effort() -> None:
    settings = OpenAISettings.from_environ({})

    assert settings.model == "gpt-6.3-astra"
    assert settings.model == OPENAI_DEFAULT_MODEL
    assert settings.effort == "medium"
    assert settings.kill_switch is False


def test_openai_settings_read_their_own_variables_and_ignore_claudes() -> None:
    settings = OpenAISettings.from_environ(
        {
            "BG_OPENAI_MODEL": " gpt-6-luna ",
            "BG_OPENAI_DIFFICULTY": "HARD",
            "BG_OPENAI_KILL_SWITCH": "on",
            "BG_CLAUDE_MODEL": "claude-haiku-5-5",
            "BG_CLAUDE_DIFFICULTY": "easy",
        }
    )

    assert (settings.model, settings.effort, settings.kill_switch) == (
        "gpt-6-luna",
        "high",
        True,
    )


@pytest.mark.parametrize(
    ("variable", "value", "message"),
    [
        ("BG_OPENAI_MODEL", "two words", "BG_OPENAI_MODEL is a model id"),
        ("BG_OPENAI_DIFFICULTY", "insane", "BG_OPENAI_DIFFICULTY is easy"),
        ("BG_OPENAI_KILL_SWITCH", "maybe", "BG_OPENAI_KILL_SWITCH is true or false"),
    ],
)
def test_an_invalid_openai_variable_is_refused_by_name(
    variable: str, value: str, message: str
) -> None:
    with pytest.raises(InvalidConfigurationError, match=message):
        OpenAISettings.from_environ({variable: value})
