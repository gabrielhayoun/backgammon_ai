"""Structured logs (spec BG-73): events, correlation, the formatters and the redactor.

Units only: the formatter on every level and with an exception, the context variables
across concurrent tasks, the redactor, the set-up of the handler and the settings that
choose the format and the level. The scenarios that drive the app are in
``test_logs_scenarios.py``.
"""

import asyncio
import io
import json
import logging
from collections.abc import Mapping

import pytest
from pydantic import SecretStr

from backgammon_server.application.logs import (
    EVENT_NAMES,
    FIELD_NAMES,
    Correlation,
    bind,
    bind_correlation,
    current,
    event,
    fresh,
)
from backgammon_server.infrastructure.logs import (
    HANDLER_NAME,
    REDACTED,
    JsonFormatter,
    Redactor,
    TextFormatter,
    configure_logging,
    secrets_of,
)
from backgammon_server.infrastructure.settings import Settings, SettingsError

LOGGER = "backgammon_server.test"


def record(
    level: int = logging.INFO,
    message: str = "hello %s",
    *args: object,
    extra: Mapping[str, object] | None = None,
    exc_info: BaseException | None = None,
) -> logging.LogRecord:
    """Return a log record as the logging module makes it."""
    made = logging.getLogger(LOGGER).makeRecord(
        LOGGER, level, __file__, 1, message, args, None, extra=extra
    )
    if exc_info is not None:
        made.exc_info = (type(exc_info), exc_info, exc_info.__traceback__)
    return made


def as_json(
    made: logging.LogRecord, redactor: Redactor | None = None
) -> dict[str, object]:
    """Format a record as JSON, and parse the one line it must be."""
    line = JsonFormatter(redactor).format(made)
    assert "\n" not in line
    loaded = json.loads(line)
    assert isinstance(loaded, dict)
    return loaded


# --------------------------------------------------------------------- the events


def test_an_event_says_its_name_and_its_fields() -> None:
    assert event("http.request", method="GET", status=200) == {
        "event": "http.request",
        "fields": {"method": "GET", "status": 200},
    }


def test_the_contract_names_are_a_closed_set() -> None:
    assert "command.applied" in EVENT_NAMES
    assert all("." in name for name in EVENT_NAMES), "every event is area.what"
    assert {"user_id", "duration_ms", "error_code"} <= FIELD_NAMES
    assert not FIELD_NAMES & {"request_id", "match_id", "command_id", "connection_id"}


# --------------------------------------------------------------------- correlation


def test_ids_are_bound_for_a_block_and_restored_after_it() -> None:
    assert current() == Correlation()
    with bind(request_id="r-1"):
        with bind(match_id="m-1", command_id="c-1"):
            assert current() == Correlation(
                request_id="r-1", match_id="m-1", command_id="c-1"
            )
        assert current() == Correlation(request_id="r-1")
    assert current() == Correlation()


def test_a_block_restores_the_ids_even_when_it_fails() -> None:
    with pytest.raises(ZeroDivisionError), bind(match_id="m-1"):
        1 / 0  # noqa: B018 (the failure is the point)

    assert current().match_id is None


def test_the_fields_of_a_correlation_are_those_that_are_set() -> None:
    assert Correlation(request_id="r", command_id="c").fields() == {
        "request_id": "r",
        "command_id": "c",
    }
    assert Correlation().fields() == {}


def test_concurrent_tasks_never_see_each_others_ids() -> None:
    async def work(name: str, pause: float) -> list[str | None]:
        with bind(match_id=name):
            seen = [current().match_id]
            await asyncio.sleep(pause)
            seen.append(current().match_id)
        seen.append(current().match_id)
        return seen

    async def both() -> list[list[str | None]]:
        return list(await asyncio.gather(work("a", 0.02), work("b", 0.01)))

    assert asyncio.run(both()) == [["a", "a", None], ["b", "b", None]]


def test_a_task_started_inside_a_block_inherits_its_ids_and_fresh_clears_them() -> None:
    async def child() -> tuple[Correlation, Correlation]:
        inherited = current()
        with fresh(match_id="m-2"):
            return inherited, current()

    async def parent() -> tuple[Correlation, Correlation]:
        with bind(request_id="r-1", match_id="m-1", command_id="c-1"):
            return await asyncio.create_task(child())

    inherited, started_fresh = asyncio.run(parent())

    assert inherited == Correlation(request_id="r-1", match_id="m-1", command_id="c-1")
    assert started_fresh == Correlation(match_id="m-2")


def test_a_correlation_kept_by_a_sender_can_be_bound_again_elsewhere() -> None:
    with bind(request_id="r-1", connection_id="k-1"):
        sent = current()

    with bind_correlation(sent):
        assert current() == sent
    assert current() == Correlation()


# --------------------------------------------------------------------- the JSON line


@pytest.mark.parametrize(
    "level",
    [logging.DEBUG, logging.INFO, logging.WARNING, logging.ERROR, logging.CRITICAL],
)
def test_a_json_line_has_the_required_keys_at_every_level(level: int) -> None:
    line = as_json(record(level, "hello %s", "world"))

    assert line["level"] == logging.getLevelName(level)
    assert line["logger"] == LOGGER
    assert line["message"] == "hello world"
    assert line["event"] == "log", "a call that names no event is a plain log"
    stamp = line["time"]
    assert isinstance(stamp, str)
    assert stamp.endswith("Z")
    assert stamp[4] == "-"
    assert stamp[10] == "T"
    assert stamp[19] == "."


def test_a_json_line_carries_the_event_its_fields_and_the_correlation() -> None:
    made = record(
        extra=event("command.applied", user_id="u-1", action="RollDice", turn_id=3)
    )

    with bind(request_id="r-1", connection_id="k-1", match_id="m-1", command_id="c-1"):
        line = as_json(made)

    assert line["event"] == "command.applied"
    assert (line["request_id"], line["connection_id"]) == ("r-1", "k-1")
    assert (line["match_id"], line["command_id"]) == ("m-1", "c-1")
    assert (line["user_id"], line["action"], line["turn_id"]) == ("u-1", "RollDice", 3)


def test_a_line_leaves_out_the_ids_and_fields_that_do_not_apply() -> None:
    line = as_json(record(extra=event("http.request", status=200, error_code=None)))

    assert set(line) == {"time", "level", "logger", "event", "message", "status"}


def test_fields_the_contract_does_not_name_or_that_are_not_scalars_are_dropped() -> (
    None
):
    made = record(
        extra={
            "event": "http.request",
            "fields": {"status": 200, "password": "p", "route": ["a"], "method": {}},
        }
    )

    assert as_json(made)["status"] == 200
    assert not {"password", "route", "method"} & set(as_json(made))


def test_a_line_with_an_exception_names_its_type_and_holds_its_traceback() -> None:
    try:
        msg = "the store is on fire"
        raise RuntimeError(msg)
    except RuntimeError as error:
        line = as_json(record(logging.ERROR, "it failed", exc_info=error))

    assert line["exc_type"] == "RuntimeError"
    exception = line["exception"]
    assert isinstance(exception, str)
    assert "Traceback" in exception
    assert "the store is on fire" in exception


def test_a_message_with_newlines_is_still_one_line() -> None:
    line = JsonFormatter().format(record(message="first\nsecond\r\n"))

    assert "\n" not in line
    assert "\r" not in line
    assert json.loads(line)["message"] == "first\nsecond\r\n"


# --------------------------------------------------------------------- the text line


def test_a_text_line_reads_time_level_logger_message_then_the_fields() -> None:
    made = record(
        logging.WARNING, "slow %s", "socket", extra=event("socket.slow", limit=64)
    )

    with bind(match_id="m-1"):
        line = TextFormatter().format(made)

    time, level, logger, *rest = line.split()
    assert time.endswith("Z")
    assert level == "WARNING"
    assert logger == LOGGER
    assert rest == [
        "slow",
        "socket",
        "event=socket.slow",
        "match_id=m-1",
        "limit=64",
    ]


def test_a_text_line_follows_with_the_traceback_and_keeps_a_message_to_one_line() -> (
    None
):
    try:
        msg = "boom"
        raise ValueError(msg)
    except ValueError as error:
        line = TextFormatter().format(
            record(logging.ERROR, "forged\nINFO fake line", exc_info=error)
        )

    first, _, traceback = line.partition("\n")
    assert "forged\\nINFO fake line" in first
    assert "Traceback" in traceback
    assert "ValueError: boom" in traceback


def test_a_text_field_with_spaces_is_quoted() -> None:
    line = TextFormatter().format(record(extra=event("server.config", variable="A B")))

    assert 'variable="A B"' in line


# --------------------------------------------------------------------- the redactor


def test_the_redactor_masks_the_literal_secrets_wherever_they_are() -> None:
    redactor = Redactor(["canary-api-key-1", "short"])

    scrubbed = redactor.scrub(
        "key canary-api-key-1 and canary-api-key-1, but short stays"
    )

    assert scrubbed == f"key {REDACTED} and {REDACTED}, but short stays"


def test_the_redactor_masks_what_a_secret_looks_like() -> None:
    redactor = Redactor()

    text = redactor.scrub(
        "token bgb_AbCdEf123456 header Authorization: Bearer abcdef123456 "
        "cookie bg_session=xyz789xyz789; key sk-ant-api03-AAAAAAAAAAAA "
        "url postgresql://app:s3cretpw@db:5432/x"
    )

    for secret in ("AbCdEf123456", "abcdef123456", "xyz789xyz789", "api03", "s3cretpw"):
        assert secret not in text
    assert "postgresql://app:" in text
    assert "@db:5432/x" in text


def test_the_json_and_text_lines_are_scrubbed_in_the_message_fields_and_traceback() -> (
    None
):
    redactor = Redactor(["hunter2-hunter2"])
    try:
        msg = "cannot connect to postgresql://u:hunter2-hunter2@h/db"
        raise ConnectionError(msg)
    except ConnectionError as error:
        made = record(
            logging.ERROR,
            "db %s",
            "hunter2-hunter2",
            extra=event("health.database", path="/x/hunter2-hunter2"),
            exc_info=error,
        )

    for formatted in (
        JsonFormatter(redactor).format(made),
        TextFormatter(redactor).format(made),
    ):
        assert "hunter2" not in formatted
        assert REDACTED in formatted


def test_the_secrets_of_a_process_are_its_database_url_and_its_secret_variables() -> (
    None
):
    settings = Settings.from_environ(
        {"BG_ENV": "development", "BG_DATABASE_URL": "postgresql://app:pw-canary@db/x"}
    )
    environ = {
        "BG_ANTHROPIC_API_KEY": "anthropic-canary",
        "BG_OPENAI_API_KEY": "openai-canary",
        "BG_BOT_TOKEN": "bgb_token-canary",
        "BG_DATABASE_PASSWORD": "dbpw-canary",
        "BG_PORT": "8000",
        "BG_OPENAI_MODEL": "gpt",
        "BG_ANTHROPIC_API_KEY_EMPTY_ONE_API_KEY": "",
    }

    found = secrets_of(settings, environ)

    assert {
        "postgresql://app:pw-canary@db/x",
        "pw-canary",
        "anthropic-canary",
        "openai-canary",
        "bgb_token-canary",
        "dbpw-canary",
    } <= set(found)
    assert "8000" not in found
    assert "gpt" not in found
    assert "" not in found


def test_a_database_url_that_cannot_be_read_as_a_url_is_masked_whole() -> None:
    settings = Settings.model_construct(database_url=SecretStr("postgresql://[broken"))

    assert secrets_of(settings, {}) == ("postgresql://[broken",)


def test_a_database_url_without_a_password_or_that_is_no_url_adds_only_itself() -> None:
    plain = Settings.from_environ(
        {"BG_ENV": "development", "BG_DATABASE_URL": "postgresql://db/x"}
    )

    assert secrets_of(plain, {}) == ("postgresql://db/x",)
    assert secrets_of(Settings(env="development"), {}) == ()


# --------------------------------------------------------------------- the set-up


def test_configuring_logging_installs_one_handler_in_the_format_and_level_asked() -> (
    None
):
    out = io.StringIO()
    settings = Settings.from_environ({"BG_LOG_FORMAT": "json", "BG_LOG_LEVEL": "debug"})

    configure_logging(settings, stream=out)
    configure_logging(settings, stream=out)  # again: it replaces its own handler
    logging.getLogger(LOGGER).debug("shown", extra=event("server.ready", total=1))

    root = logging.getLogger()
    assert [h.get_name() for h in root.handlers].count(HANDLER_NAME) == 1
    assert root.level == logging.DEBUG
    (line,) = out.getvalue().splitlines()
    assert json.loads(line)["event"] == "server.ready"


def test_the_level_hides_what_is_below_it_and_text_is_a_format_of_its_own() -> None:
    out = io.StringIO()
    settings = Settings.from_environ(
        {"BG_LOG_FORMAT": "text", "BG_LOG_LEVEL": "WARNING"}
    )

    configure_logging(settings, stream=out)
    logging.getLogger(LOGGER).info("hidden")
    logging.getLogger(LOGGER).warning("shown")

    (line,) = out.getvalue().splitlines()
    assert line.split(" ")[1] == "WARNING"
    assert not line.startswith("{")


def test_uvicorn_logs_through_the_same_handler_without_access_lines() -> None:
    out = io.StringIO()
    configure_logging(Settings.from_environ({"BG_LOG_FORMAT": "json"}), stream=out)

    logging.getLogger("uvicorn.error").info("Application startup complete.")
    logging.getLogger("uvicorn.access").info(
        '127.0.0.1 - "GET /x?token=1 HTTP/1.1" 200'
    )
    logging.getLogger("uvicorn.error").info(
        '%s - "WebSocket %s" [accepted]', "127.0.0.1:5", "/ws/matches/m-1?x=1"
    )
    logging.getLogger("uvicorn.error").info("connection open")
    logging.getLogger("uvicorn.error").info("connection closed")

    (line,) = out.getvalue().splitlines()
    assert json.loads(line)["message"] == "Application startup complete."


def test_http_libraries_stay_at_warning() -> None:
    configure_logging(Settings(), stream=io.StringIO())

    assert logging.getLogger("httpx").level == logging.WARNING
    assert logging.getLogger("anthropic").level == logging.WARNING


# --------------------------------------------------------------------- the settings


def test_the_format_defaults_to_json_in_production_and_text_in_development() -> None:
    assert Settings.from_environ({}).log_format == "json"
    assert Settings.from_environ({"BG_ENV": "development"}).log_format == "text"
    assert Settings().log_format == "json"
    assert Settings(env="development").log_format == "text"


def test_the_format_and_the_level_can_be_set_in_any_case_and_default_to_info() -> None:
    settings = Settings.from_environ({"BG_LOG_FORMAT": "JSON", "BG_LOG_LEVEL": "error"})

    assert (settings.log_format, settings.log_level) == ("json", "ERROR")
    assert Settings.from_environ({}).log_level == "INFO"
    assert (
        Settings.from_environ({"BG_ENV": "development", "BG_LOG_FORMAT": ""}).log_format
        == "text"
    )


@pytest.mark.parametrize(
    ("variable", "value"), [("BG_LOG_FORMAT", "xml"), ("BG_LOG_LEVEL", "loud")]
)
def test_a_format_or_level_that_does_not_exist_is_refused_naming_its_variable(
    variable: str, value: str
) -> None:
    with pytest.raises(SettingsError, match=variable):
        Settings.from_environ({variable: value})


def test_the_settings_repr_hides_the_database_password() -> None:
    settings = Settings.from_environ(
        {"BG_ENV": "development", "BG_DATABASE_URL": "postgresql://app:pw-canary@db/x"}
    )

    assert "pw-canary" not in repr(settings)
    assert "pw-canary" not in str(settings)
    assert "pw-canary" not in settings.model_dump_json()
