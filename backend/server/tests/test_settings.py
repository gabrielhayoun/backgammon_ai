"""The server's settings, read from ``BG_`` environment variables.

Spec BG-23, U001; the origins allowed to open a match's socket: spec BG-24, U001; the
folder of the built frontend: spec BG-29, U008.
"""

from pathlib import Path

import pytest
from pydantic import ValidationError

from backgammon_server.infrastructure.catalogue import BOT_DEADLINE, BotTuning
from backgammon_server.infrastructure.settings import (
    DEVELOPMENT_ORIGINS,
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


def test_the_database_url_is_read_as_a_secret() -> None:
    url = "postgresql://backgammon:hunter2@db.example:5432/backgammon"

    settings = Settings.from_environ({"BG_DATABASE_URL": url})

    assert settings.database_url is not None
    assert settings.database_url.get_secret_value() == url
    assert "hunter2" not in repr(settings)
    assert "hunter2" not in str(settings)


@pytest.mark.parametrize("environ", [{}, {"BG_DATABASE_URL": ""}])
def test_without_a_database_url_there_is_none(environ: dict[str, str]) -> None:
    assert Settings.from_environ(environ).database_url is None


def test_the_folder_of_the_built_frontend_is_read_as_a_path() -> None:
    settings = Settings.from_environ({"BG_STATIC_DIR": "/app/static"})

    assert settings.static_dir == Path("/app/static")


@pytest.mark.parametrize("environ", [{}, {"BG_STATIC_DIR": ""}])
def test_without_a_folder_of_the_frontend_the_server_serves_the_api_alone(
    environ: dict[str, str],
) -> None:
    assert Settings.from_environ(environ).static_dir is None


def test_unknown_bg_variables_and_other_variables_are_ignored() -> None:
    environ = {
        "BG_NOT_A_SETTING": "ignored",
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


# --------------------------------------------------------------------- allowed origins


def test_development_allows_the_frontend_development_server_by_default() -> None:
    settings = Settings.from_environ(DEVELOPMENT)

    assert settings.allowed_origins == DEVELOPMENT_ORIGINS
    assert DEVELOPMENT_ORIGINS == ("http://localhost:3000", "http://127.0.0.1:3000")


def test_production_allows_no_browser_origin_by_default() -> None:
    assert Settings.from_environ({}).allowed_origins == ()
    assert Settings().allowed_origins == ()


def test_allowed_origins_are_a_comma_separated_list_in_canonical_form() -> None:
    environ = {
        "BG_ALLOWED_ORIGINS": (
            " https://Play.Example.com:443 , http://localhost:3000,,"
            "HTTP://[::1]:8080, http://example.com:80, http://localhost:3000"
        )
    }

    assert Settings.from_environ(environ).allowed_origins == (
        "https://play.example.com",
        "http://localhost:3000",
        "http://[::1]:8080",
        "http://example.com",
    )


def test_an_explicit_list_replaces_the_development_default() -> None:
    environ = DEVELOPMENT | {"BG_ALLOWED_ORIGINS": "https://play.example.com"}

    assert Settings.from_environ(environ).allowed_origins == (
        "https://play.example.com",
    )


def test_the_model_takes_a_sequence_of_origins_too() -> None:
    settings = Settings(allowed_origins=("HTTPS://Example.com:8443",))

    assert settings.allowed_origins == ("https://example.com:8443",)


@pytest.mark.parametrize(
    "origin",
    [
        "localhost:3000",
        "ftp://example.com",
        "https://example.com/",
        "https://example.com/play",
        "https://example.com?tab=1",
        "https://example.com#top",
        "https://player@example.com",
        "https://",
        "http://example.com:99999",
        "http://example.com:port",
        "https://bücher.example",
        "null",
    ],
)
def test_an_entry_that_is_not_an_origin_is_refused_naming_the_variable(
    origin: str,
) -> None:
    with pytest.raises(SettingsError) as raised:
        Settings.from_environ({"BG_ALLOWED_ORIGINS": f"http://localhost:3000,{origin}"})

    message = str(raised.value)
    assert "BG_ALLOWED_ORIGINS: " in message
    assert f"{origin!r} is not an origin" in message


# --------------------------------------------------------------------- BG-52


def test_the_session_and_guest_settings_have_safe_defaults() -> None:
    settings = Settings.from_environ({})

    assert settings.session_lifetime_days == 30
    assert settings.session_renewal_hours == 24
    assert settings.guest_retention_days == 30
    assert settings.guest_sessions_per_hour == 120


def test_each_session_and_guest_setting_is_read_from_its_variable() -> None:
    settings = Settings.from_environ(
        {
            "BG_SESSION_LIFETIME_DAYS": "7",
            "BG_SESSION_RENEWAL_HOURS": "6",
            "BG_GUEST_RETENTION_DAYS": "90",
            "BG_GUEST_SESSIONS_PER_HOUR": "5",
        }
    )

    assert settings.session_lifetime_days == 7
    assert settings.session_renewal_hours == 6
    assert settings.guest_retention_days == 90
    assert settings.guest_sessions_per_hour == 5


def test_an_empty_session_setting_takes_its_default() -> None:
    settings = Settings.from_environ(
        {"BG_SESSION_LIFETIME_DAYS": "", "BG_GUEST_SESSIONS_PER_HOUR": ""}
    )

    assert (settings.session_lifetime_days, settings.guest_sessions_per_hour) == (
        30,
        120,
    )


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("BG_SESSION_LIFETIME_DAYS", "0"),
        ("BG_SESSION_LIFETIME_DAYS", "-3"),
        ("BG_SESSION_LIFETIME_DAYS", "a month"),
        ("BG_SESSION_LIFETIME_DAYS", "1.5"),
        ("BG_SESSION_RENEWAL_HOURS", "0"),
        ("BG_GUEST_RETENTION_DAYS", "0"),
        ("BG_GUEST_RETENTION_DAYS", "soon"),
        ("BG_GUEST_SESSIONS_PER_HOUR", "0"),
        ("BG_GUEST_SESSIONS_PER_HOUR", "many"),
    ],
)
def test_a_setting_that_is_not_a_positive_whole_number_is_refused_by_name(
    variable: str, value: str
) -> None:
    with pytest.raises(SettingsError) as refused:
        Settings.from_environ({variable: value})

    assert refused.value.args[0].startswith("the server cannot run with these settings")
    assert f"{variable}:" in str(refused.value)
    assert repr(value) in str(refused.value)


@pytest.mark.parametrize(
    ("lifetime", "renewal", "valid"),
    [("1", "23", True), ("1", "24", False), ("1", "25", False), ("30", "719", True)],
)
def test_the_renewal_must_be_shorter_than_the_lifetime(
    lifetime: str, renewal: str, valid: bool
) -> None:
    environ = {
        "BG_SESSION_LIFETIME_DAYS": lifetime,
        "BG_SESSION_RENEWAL_HOURS": renewal,
    }
    if valid:
        assert Settings.from_environ(environ).session_renewal_hours == int(renewal)
        return

    with pytest.raises(SettingsError) as refused:
        Settings.from_environ(environ)

    assert "BG_SESSION_RENEWAL_HOURS must be shorter than BG_SESSION_LIFETIME_DAYS" in (
        str(refused.value)
    )


# ------------------------------------------------------------------- the bots (BG-63)


def test_the_bot_settings_default_to_what_the_benchmarks_measured() -> None:
    settings = Settings.from_environ({})

    assert (settings.bot_deadline, settings.bot_budget) == (BOT_DEADLINE, 4.0)
    assert settings.bot_budget == BotTuning().budget
    assert settings.pool_workers is None


def test_each_bot_setting_is_read_from_its_variable() -> None:
    settings = Settings.from_environ(
        {"BG_BOT_DEADLINE": "8.5", "BG_BOT_BUDGET": "6", "BG_POOL_WORKERS": "3"}
    )

    assert (settings.bot_deadline, settings.bot_budget) == (8.5, 6.0)
    assert settings.pool_workers == 3


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("BG_BOT_DEADLINE", "0"),
        ("BG_BOT_DEADLINE", "soon"),
        ("BG_BOT_BUDGET", "-1"),
        ("BG_POOL_WORKERS", "0"),
        ("BG_POOL_WORKERS", "many"),
        ("BG_POOL_WORKERS", "1.5"),
    ],
)
def test_a_bot_setting_that_is_not_positive_is_refused_by_name(
    variable: str, value: str
) -> None:
    with pytest.raises(SettingsError, match=variable):
        Settings.from_environ({variable: value})


@pytest.mark.parametrize(
    ("deadline", "budget"), [("5", "5"), ("3", "4"), ("1", "4")], ids=str
)
def test_the_search_budget_must_be_shorter_than_the_deadline(
    deadline: str, budget: str
) -> None:
    with pytest.raises(SettingsError, match="BG_BOT_BUDGET must be shorter"):
        Settings.from_environ({"BG_BOT_DEADLINE": deadline, "BG_BOT_BUDGET": budget})


# --------------------------------------------------------------------- BG-65


def test_the_paid_models_settings_default_to_the_owner_s_budget() -> None:
    settings = Settings.from_environ({})

    assert settings.claude_kill_switch is False
    assert settings.claude_difficulty == "medium"
    assert settings.openai_kill_switch is False
    assert settings.openai_difficulty == "medium"
    assert settings.llm_daily_budget_usd == 100.0
    assert settings.llm_deadline == 45.0
    assert settings.llm_usage_retention_days == 90


def test_each_paid_model_setting_is_read_from_its_variable() -> None:
    settings = Settings.from_environ(
        {
            "BG_CLAUDE_KILL_SWITCH": "on",
            "BG_CLAUDE_DIFFICULTY": "Hard",
            "BG_OPENAI_KILL_SWITCH": "yes",
            "BG_OPENAI_DIFFICULTY": "EASY",
            "BG_LLM_DAILY_BUDGET_USD": "2.5",
            "BG_LLM_DEADLINE": "30",
            "BG_LLM_USAGE_RETENTION_DAYS": "400",
        }
    )

    assert settings.claude_kill_switch is True
    assert settings.claude_difficulty == "hard"
    assert settings.openai_kill_switch is True
    assert settings.openai_difficulty == "easy"
    assert settings.llm_daily_budget_usd == 2.5
    assert settings.llm_deadline == 30.0
    assert settings.llm_usage_retention_days == 400


def test_a_budget_of_nothing_is_allowed_and_turns_the_paid_models_off() -> None:
    assert (
        Settings.from_environ({"BG_LLM_DAILY_BUDGET_USD": "0"}).llm_daily_budget_usd
        == 0
    )


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("BG_LLM_DAILY_BUDGET_USD", "-1"),
        ("BG_LLM_DAILY_BUDGET_USD", "inf"),
        ("BG_LLM_DEADLINE", "0"),
        ("BG_LLM_DEADLINE", "nan"),
        ("BG_LLM_USAGE_RETENTION_DAYS", "0"),
        ("BG_CLAUDE_DIFFICULTY", "brutal"),
        ("BG_CLAUDE_KILL_SWITCH", "perhaps"),
        ("BG_OPENAI_DIFFICULTY", "brutal"),
        ("BG_OPENAI_KILL_SWITCH", "perhaps"),
    ],
)
def test_a_bad_paid_model_setting_is_refused_by_name(name: str, value: str) -> None:
    with pytest.raises(SettingsError, match=name):
        Settings.from_environ({name: value})


def test_the_api_key_is_no_setting_and_never_in_an_error() -> None:
    environ = {"BG_ANTHROPIC_API_KEY": "sk-not-a-real-key", "BG_LLM_DEADLINE": "-3"}

    with pytest.raises(SettingsError) as refused:
        Settings.from_environ(environ)

    assert "sk-not-a-real-key" not in str(refused.value)
    assert "anthropic" not in repr(Settings.from_environ({"BG_ANTHROPIC_API_KEY": "x"}))


def test_the_openai_key_is_no_setting_either_and_never_in_an_error() -> None:
    environ = {"BG_OPENAI_API_KEY": "sk-not-a-real-key", "BG_OPENAI_DIFFICULTY": "no"}

    with pytest.raises(SettingsError) as refused:
        Settings.from_environ(environ)

    assert "sk-not-a-real-key" not in str(refused.value)
    assert "BG_OPENAI_DIFFICULTY" in str(refused.value)
    assert "openai_api_key" not in repr(
        Settings.from_environ(environ | {"BG_OPENAI_DIFFICULTY": "hard"})
    )


# --------------------------------------------------------------------- BG-67


def test_the_arena_settings_default_to_a_small_paced_show() -> None:
    settings = Settings.from_environ({})

    assert settings.arena_matches == 2
    assert settings.arena_pace == 1.5
    assert settings.arena_paid_matches == 1
    assert settings.arena_workers == 2


def test_each_arena_setting_is_read_from_its_variable() -> None:
    settings = Settings.from_environ(
        {
            "BG_ARENA_MATCHES": "5",
            "BG_ARENA_PACE": "0",
            "BG_ARENA_PAID_MATCHES": "0",
            "BG_ARENA_WORKERS": "1",
        }
    )

    assert settings.arena_matches == 5
    assert settings.arena_pace == 0
    assert settings.arena_paid_matches == 0
    assert settings.arena_workers == 1


def test_an_arena_of_no_match_is_allowed_and_turns_it_off() -> None:
    assert Settings.from_environ({"BG_ARENA_MATCHES": "0"}).arena_matches == 0


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("BG_ARENA_MATCHES", "-1"),
        ("BG_ARENA_PACE", "-0.5"),
        ("BG_ARENA_PACE", "nan"),
        ("BG_ARENA_PAID_MATCHES", "-1"),
        ("BG_ARENA_WORKERS", "0"),
    ],
)
def test_an_arena_setting_out_of_range_is_refused_naming_its_variable(
    variable: str, value: str
) -> None:
    with pytest.raises(SettingsError, match=variable):
        Settings.from_environ({variable: value})


def test_a_value_that_is_no_mapping_is_refused_by_the_validation_itself() -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate(["BG_ENV", "development"])
