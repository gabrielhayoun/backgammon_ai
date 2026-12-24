"""The server's settings, read from ``BG_`` environment variables (spec BG-23, U001)."""

import pytest
from pydantic import ValidationError

from backgammon_server.infrastructure.settings import (
    ENV_PREFIX,
    Settings,
    SettingsError,
)

DEVELOPMENT = {"BG_ENV": "development"}


def test_settings_variables_start_with_the_bg_prefix() -> None:
    assert ENV_PREFIX == "BG_"


def test_an_empty_environment_runs_production_with_secure_cookies() -> None:
    settings = Settings.from_environ({})

    assert settings.env == "production"
    assert settings.cookie_secure is True
    assert settings == Settings()


def test_development_may_turn_secure_cookies_off() -> None:
    settings = Settings.from_environ(DEVELOPMENT | {"BG_COOKIE_SECURE": "false"})

    assert (settings.env, settings.cookie_secure) == ("development", False)


def test_development_keeps_secure_cookies_unless_told_otherwise() -> None:
    assert Settings.from_environ(DEVELOPMENT).cookie_secure is True


@pytest.mark.parametrize(
    ("text", "secure"),
    [
        ("true", True),
        ("True", True),
        ("1", True),
        ("yes", True),
        ("on", True),
        ("false", False),
        ("FALSE", False),
        ("0", False),
        ("no", False),
        ("off", False),
    ],
)
def test_a_boolean_takes_any_usual_spelling(text: str, secure: bool) -> None:
    settings = Settings.from_environ(DEVELOPMENT | {"BG_COOKIE_SECURE": text})

    assert settings.cookie_secure is secure


@pytest.mark.parametrize(
    "environ",
    [{"BG_COOKIE_SECURE": "false"}, {"BG_ENV": "production", "BG_COOKIE_SECURE": "0"}],
)
def test_production_refuses_insecure_cookies(environ: dict[str, str]) -> None:
    with pytest.raises(SettingsError) as raised:
        Settings.from_environ(environ)

    message = str(raised.value)
    assert "BG_COOKIE_SECURE=false" in message
    assert "BG_ENV=development" in message


def test_the_model_itself_refuses_insecure_cookies_in_production() -> None:
    with pytest.raises(ValidationError, match="only for local development"):
        Settings(env="production", cookie_secure=False)


@pytest.mark.parametrize(
    ("name", "value"), [("BG_ENV", "staging"), ("BG_COOKIE_SECURE", "maybe")]
)
def test_a_bad_value_is_refused_naming_its_variable(name: str, value: str) -> None:
    with pytest.raises(SettingsError) as raised:
        Settings.from_environ(DEVELOPMENT | {name: value})

    message = str(raised.value)
    assert f"{name}: " in message
    assert f"(got {value!r})" in message


def test_a_settings_error_is_a_value_error_raised_from_the_validation() -> None:
    with pytest.raises(SettingsError) as raised:
        Settings.from_environ({"BG_ENV": "staging"})

    assert isinstance(raised.value, ValueError)
    assert isinstance(raised.value.__cause__, ValidationError)


def test_unknown_bg_variables_and_other_variables_are_ignored() -> None:
    environ = {
        "BG_DATABASE_URL": "postgresql://localhost/backgammon",
        "BG_ANTHROPIC_API_KEY": "not-a-real-key",
        "ENV": "development",
        "bg_env": "development",
        "PATH": "/usr/bin",
    }

    assert Settings.from_environ(environ) == Settings()


def test_an_empty_value_counts_as_unset() -> None:
    assert Settings.from_environ({"BG_ENV": "", "BG_COOKIE_SECURE": ""}) == Settings()


def test_settings_cannot_be_changed_in_place() -> None:
    settings = Settings()
    field = "cookie_secure"

    with pytest.raises(ValidationError, match="frozen"):
        setattr(settings, field, False)
