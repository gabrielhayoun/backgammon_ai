"""The metrics settings: ``BG_METRICS_ENABLED`` and ``BG_METRICS_TOKEN`` (BG-74)."""

import pytest

from backgammon_server.infrastructure.settings import Settings, SettingsError

TOKEN = "0123456789abcdef-the-scrape-token"  # noqa: S105 (a test's token)


def test_metrics_are_off_in_production_and_on_in_development_by_default() -> None:
    assert Settings.from_environ({}).metrics_enabled is False
    assert Settings.from_environ({"BG_ENV": "development"}).metrics_enabled is True


@pytest.mark.parametrize("env", ["production", "development"])
def test_the_variable_overrides_the_default_of_the_environment(env: str) -> None:
    on = Settings.from_environ(
        {"BG_ENV": env, "BG_METRICS_ENABLED": "true", "BG_METRICS_TOKEN": TOKEN}
    )
    off = Settings.from_environ({"BG_ENV": env, "BG_METRICS_ENABLED": "false"})

    assert on.metrics_enabled is True
    assert off.metrics_enabled is False


def test_an_enabled_production_server_without_a_token_refuses_to_start() -> None:
    with pytest.raises(SettingsError, match="BG_METRICS_TOKEN"):
        Settings.from_environ({"BG_METRICS_ENABLED": "true"})


def test_a_disabled_production_server_needs_no_token() -> None:
    assert Settings.from_environ({"BG_METRICS_ENABLED": "false"}).metrics_token is None


def test_development_may_serve_metrics_without_a_token() -> None:
    settings = Settings.from_environ({"BG_ENV": "development"})

    assert settings.metrics_enabled
    assert settings.metrics_token is None


@pytest.mark.parametrize("token", ["tooshort-secret", "a"])
def test_a_token_under_sixteen_characters_is_refused_without_showing_it(
    token: str,
) -> None:
    with pytest.raises(SettingsError, match="BG_METRICS_TOKEN") as refused:
        Settings.from_environ({"BG_ENV": "development", "BG_METRICS_TOKEN": token})

    assert "got" not in str(refused.value)
    assert "tooshort-secret" not in str(refused.value)


def test_the_token_is_a_secret_that_no_repr_shows() -> None:
    settings = Settings.from_environ(
        {"BG_ENV": "development", "BG_METRICS_TOKEN": TOKEN}
    )

    assert settings.metrics_token is not None
    assert settings.metrics_token.get_secret_value() == TOKEN
    assert TOKEN not in repr(settings)
    assert TOKEN not in str(settings)
    assert TOKEN not in settings.model_dump_json()


def test_an_empty_token_counts_as_unset() -> None:
    settings = Settings.from_environ({"BG_ENV": "development", "BG_METRICS_TOKEN": ""})

    assert settings.metrics_token is None
