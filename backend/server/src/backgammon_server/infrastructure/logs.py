"""The server's log lines: JSON or text, with the correlation ids and no secret (BG-73).

:func:`configure_logging` gives the process one handler on the root logger, which writes
each record to the standard error stream in the format ``BG_LOG_FORMAT`` names:

- ``json``: one JSON object per line, the production default. A line has at least
  ``time`` (UTC, ISO 8601, milliseconds), ``level``, ``logger``, ``event`` (stable; see
  :data:`backgammon_server.application.logs.EventName`) and ``message``; then the
  correlation ids that apply (``request_id``, ``connection_id``, ``match_id``,
  ``command_id``), the event's own fields, and for an exception ``exc_type`` and
  ``exception`` (the traceback as one string, so the line stays one line).
- ``text``: the same content on one readable line, the development default; a traceback
  follows its line.

A :class:`Redactor` is the last step of both: it masks the literal secrets that the
process holds (the database URL and its password, every ``*_API_KEY``, ``*_TOKEN``,
``*_SECRET`` and ``*_PASSWORD`` variable) and what a secret looks like (a bot token, a
``Bearer`` value, the session cookie, an API key's prefix, a URL's password). Nothing
logs a credential on purpose; the redactor is the net under a mistake, such as a
driver's error that quotes a URL (ADR-018).

uvicorn's own loggers are brought under the same handler, its access log is dropped (the
request line replaces it, once), and so are the access-like lines that uvicorn writes at
``INFO`` for a WebSocket, which carry the path and the query string.

>>> import io
>>> out = io.StringIO()
>>> redactor = Redactor(["hunter2-hunter2"])
>>> redactor.scrub("postgresql://app:hunter2-hunter2@db/x and Bearer abcdefgh12345")
'postgresql://app:[redacted]@db/x and Bearer [redacted]'
"""

import json
import logging
import re
import sys
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import Final, TextIO, override
from urllib.parse import urlsplit

from backgammon_server.application.logs import (
    EXTRA_EVENT,
    EXTRA_FIELDS,
    FIELD_NAMES,
    current,
)
from backgammon_server.infrastructure.settings import Settings

__all__ = [
    "HANDLER_NAME",
    "REDACTED",
    "JsonFormatter",
    "Redactor",
    "TextFormatter",
    "configure_logging",
    "secrets_of",
]

HANDLER_NAME: Final = "backgammon-server-logs"
"""The name of the handler :func:`configure_logging` installs: it replaces its own."""

REDACTED: Final = "[redacted]"
"""What a secret is replaced with."""

UNANNOTATED_EVENT: Final = "log"
"""The event of a line whose call named none: a library's, or an ad-hoc one."""

_MIN_SECRET_LENGTH: Final = 6
"""A literal secret shorter than this is not masked: it would mask ordinary words."""

_SECRET_NAME_PARTS: Final = ("API_KEY", "_TOKEN", "_SECRET", "PASSWORD")
"""Environment variables whose names say that their values are secrets."""

_PATTERNS: Final = (
    (re.compile(r"\bbgb_[A-Za-z0-9_-]{6,}"), REDACTED),
    (re.compile(r"(?i)(\bbearer\s+)[A-Za-z0-9._~+/=-]{6,}"), rf"\1{REDACTED}"),
    (re.compile(r"(?i)(\bbg_session=)[^;\s\"']+"), rf"\1{REDACTED}"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{12,}"), REDACTED),
    (re.compile(r"(://[^/\s:@]*:)[^@\s/]+@"), rf"\1{REDACTED}@"),
)
"""What a secret looks like: a bot token, a Bearer value, the session cookie, an API
key, and the password of a URL."""

_MODULE_QUIET: Final = (
    "httpx",
    "httpx2",
    "httpcore",
    "anthropic",
    "openai",
    "websockets",
)
"""Libraries whose INFO lines would be one line per call or per socket: kept at
WARNING."""

_UVICORN: Final = ("uvicorn", "uvicorn.error")
"""The uvicorn loggers whose records go through the server's handler."""


class Redactor:
    """Masks secrets in text: literal values the process holds, and their shapes.

    :param secrets: The literal values to mask wherever they appear; values under six
        characters are ignored, since they would mask ordinary words.
    """

    __slots__ = ("_secrets",)

    def __init__(self, secrets: Iterable[str] = ()) -> None:
        """Keep the secrets, longest first, so that one holding another goes whole."""
        unique = {secret for secret in secrets if len(secret) >= _MIN_SECRET_LENGTH}
        self._secrets = tuple(sorted(unique, key=len, reverse=True))

    def scrub(self, text: str) -> str:
        """Return ``text`` with every secret masked.

        :param text: Anything that is about to be written.
        """
        for secret in self._secrets:
            text = text.replace(secret, REDACTED)
        for pattern, replacement in _PATTERNS:
            text = pattern.sub(replacement, text)
        return text


def secrets_of(settings: Settings, environ: Mapping[str, str]) -> tuple[str, ...]:
    """Return the literal secrets of a process: what its redactor must mask.

    :param settings: The settings; the database URL, and its password, are secrets.
    :param environ: The environment: every variable whose name says ``API_KEY``,
        ``_TOKEN``, ``_SECRET`` or ``PASSWORD`` holds one.
    """
    found: list[str] = []
    if settings.database_url is not None:
        url = settings.database_url.get_secret_value()
        found.append(url)
        password = _password_of(url)
        if password:
            found.append(password)
    for name, value in environ.items():
        if value and any(part in name.upper() for part in _SECRET_NAME_PARTS):
            found.append(value)
    return tuple(found)


def _password_of(url: str) -> str | None:
    """Return the password of a URL, or ``None`` if it has none or is not a URL."""
    try:
        return urlsplit(url).password
    except ValueError:
        return None


def _stamp(created: float) -> str:
    """Return a record's time as UTC ISO 8601 with milliseconds and a ``Z``."""
    moment = datetime.fromtimestamp(created, UTC)
    return moment.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _event_of(record: logging.LogRecord) -> str:
    """Return the event a record says, or :data:`UNANNOTATED_EVENT`."""
    named = getattr(record, EXTRA_EVENT, None)
    return named if isinstance(named, str) else UNANNOTATED_EVENT


def _fields_of(record: logging.LogRecord) -> dict[str, str | int | float | bool]:
    """Return the event's fields that the contract names, with a scalar value set."""
    given = getattr(record, EXTRA_FIELDS, None)
    if not isinstance(given, dict):
        return {}
    return {
        name: value
        for name, value in given.items()
        if name in FIELD_NAMES and isinstance(value, str | int | float | bool)
    }


class _Formatter(logging.Formatter):
    """What both formats share: the record's content, scrubbed."""

    def __init__(self, redactor: Redactor | None = None) -> None:
        """Keep the redactor; none masks only what looks like a secret."""
        super().__init__()
        self._redactor = Redactor() if redactor is None else redactor

    def _content(self, record: logging.LogRecord) -> dict[str, object]:
        """Return the line's parts, in the order they are written, all scrubbed."""
        scrub = self._redactor.scrub
        content: dict[str, object] = {
            "time": _stamp(record.created),
            "level": record.levelname,
            "logger": record.name,
            "event": _event_of(record),
            "message": scrub(record.getMessage()),
        }
        content.update(current().fields())
        for name, value in _fields_of(record).items():
            content[name] = scrub(value) if isinstance(value, str) else value
        exc_info = record.exc_info
        if isinstance(exc_info, tuple) and exc_info[1] is not None:
            content["exc_type"] = type(exc_info[1]).__name__
            content["exception"] = scrub(self.formatException(exc_info))
        return content


class JsonFormatter(_Formatter):
    """Writes a record as one JSON object on one line."""

    @override
    def format(self, record: logging.LogRecord) -> str:
        """Return the record as JSON: a line holds no newline, whatever it says."""
        return json.dumps(self._content(record), default=str, separators=(",", ":"))


class TextFormatter(_Formatter):
    """Writes a record as one readable line, a traceback after it."""

    @override
    def format(self, record: logging.LogRecord) -> str:
        """Return ``time LEVEL logger message key=value ...``, then a traceback."""
        content = self._content(record)
        exception = content.pop("exception", None)
        stamp = str(content.pop("time"))
        level = str(content.pop("level"))
        logger = str(content.pop("logger"))
        message = str(content.pop("message")).replace("\r", "\\r").replace("\n", "\\n")
        pairs = " ".join(f"{name}={_plain(value)}" for name, value in content.items())
        line = f"{stamp} {level:<8} {logger} {message} {pairs}".rstrip()
        return line if exception is None else f"{line}\n{exception}"


def _plain(value: object) -> str:
    """Write a field's value for a text line: quoted if it holds a space."""
    text = str(value).replace("\r", "\\r").replace("\n", "\\n")
    return json.dumps(text) if " " in text or not text else text


class _DropUvicornAccessLines(logging.Filter):
    """Drops the lines uvicorn writes about a WebSocket at INFO.

    They look like an access log (``addr - "WebSocket /path?query" [accepted]``) and
    carry the path and the query string, which a line of this server never does; the
    ``socket.*`` events say the same, once.
    """

    @override
    def filter(self, record: logging.LogRecord) -> bool:
        """Keep every record but uvicorn's access-like and connection lines."""
        if not record.name.startswith("uvicorn"):
            return True
        message = str(record.msg)
        return not (
            message.startswith('%s - "')
            or message in {"connection open", "connection closed"}
        )


def configure_logging(
    settings: Settings,
    *,
    environ: Mapping[str, str] | None = None,
    stream: TextIO | None = None,
) -> logging.Handler:
    """Make the process log in the settings' format and level, and redact secrets.

    It installs one handler on the root logger, replacing the one an earlier call
    installed, so calling it again changes nothing but what the arguments say. It sets
    the root's level to ``BG_LOG_LEVEL``, brings uvicorn's loggers under the handler,
    turns its access log off, and keeps the HTTP libraries at ``WARNING``.

    :param settings: ``log_format`` and ``log_level``, and the database URL to mask.
    :param environ: The environment whose secrets to mask; none by default.
    :param stream: Where to write; the standard error stream by default.
    :return: The installed handler.
    """
    redactor = Redactor(secrets_of(settings, {} if environ is None else environ))
    formatter: logging.Formatter = (
        JsonFormatter(redactor)
        if settings.log_format == "json"
        else TextFormatter(redactor)
    )
    handler = logging.StreamHandler(sys.stderr if stream is None else stream)
    handler.set_name(HANDLER_NAME)
    handler.setFormatter(formatter)
    handler.addFilter(_DropUvicornAccessLines())
    root = logging.getLogger()
    for old in [h for h in root.handlers if h.get_name() == HANDLER_NAME]:
        root.removeHandler(old)
    root.addHandler(handler)
    root.setLevel(settings.log_level)
    for name in _UVICORN:
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
        logger.setLevel(logging.NOTSET)
    access = logging.getLogger("uvicorn.access")
    access.handlers.clear()
    access.disabled = True
    for name in _MODULE_QUIET:
        logging.getLogger(name).setLevel(logging.WARNING)
    return handler
