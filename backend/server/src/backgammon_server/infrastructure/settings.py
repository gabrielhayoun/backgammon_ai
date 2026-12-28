"""The server's settings, read from environment variables with the ``BG_`` prefix.

The composition root reads them once, when uvicorn builds the app
(:func:`backgammon_server.main.create_app`), and hands each part to what needs it. The
settings are:

- ``BG_ENV``: ``production`` (the default) or ``development``;
- ``BG_LOG_FORMAT``: how a log line is written: ``json`` (one JSON object per line, the
  default in production) or ``text`` (one readable line, the default in development),
  in any case (BG-73, ADR-018).
- ``BG_LOG_LEVEL``: the least severe level that is logged, ``INFO`` by default:
  ``DEBUG``, ``INFO``, ``WARNING``, ``ERROR`` or ``CRITICAL``, in any case.
- ``BG_METRICS_ENABLED``: whether ``GET /metrics`` serves the Prometheus metrics: on in
  development and off in production, unless told (BG-74, ADR-018);
- ``BG_METRICS_TOKEN``: the Bearer token that ``/metrics`` needs, at least 16
  characters. It is a secret: it never appears in a ``repr``, a log line or an error
  message. When it is set the endpoint always asks for it; without it development serves
  the metrics to anyone, and production refuses to start with the metrics on.
- ``BG_COOKIE_SECURE``: whether the session cookie carries the ``Secure`` attribute,
  ``true`` by default. Some browsers refuse a Secure cookie over ``http://localhost``,
  so local development may turn it off, and only local development: production
  refuses ``false``;
- ``BG_ALLOWED_ORIGINS``: the origins of the pages that may open a match's socket,
  separated by commas, such as ``https://play.example.com`` (BG-24). A browser names
  its page's origin on every WebSocket handshake, and the socket refuses any other, so
  that a hostile site cannot play with its visitors' cookies. In development it allows
  the frontend's development server (:data:`DEVELOPMENT_ORIGINS`) unless told
  otherwise; in production it allows none until the deployment names its own.
- ``BG_DATABASE_URL``: the PostgreSQL database, such as
  ``postgresql://user:password@host:5432/backgammon``, unset by default (BG-35). It is a
  secret: it never appears in a ``repr``, a log line or an error message. The server
  keeps its data there, and the migrations (``backgammon-db``) apply to it; without it,
  development keeps everything in memory and warns at startup that nothing survives a
  restart (BG-36), while production refuses to start (BG-37, in
  :func:`backgammon_server.main.database_for`, so the tools that only read the
  settings, such as ``backgammon-db``, are not affected).
- ``BG_STATIC_DIR``: the folder of the built frontend, such as ``/app/static`` in the
  Docker image (BG-29), unset by default. When it is set, the server also serves the
  single-page app from it, and refuses to start if it holds no ``index.html``.
- ``BG_SESSION_LIFETIME_DAYS``: how long a guest's session lasts from its creation or
  last extension, 30 by default (BG-52, ADR-010).
- ``BG_SESSION_RENEWAL_HOURS``: how soon after its last extension a session in use is
  extended again, 24 by default: one write a day for a guest who keeps coming back. It
  must be shorter than the lifetime.
- ``BG_GUEST_RETENTION_DAYS``: how long after its last session expired a guest that
  never started a match is removed by ``backgammon-guests clean-up``, 30 by default.
- ``BG_GUEST_SESSIONS_PER_HOUR``: how many guests one client address may create in an
  hour, 120 by default; more get 429.
- ``BG_BOT_DEADLINE``: the seconds a built-in bot may think in the process pool before
  the heuristic bot decides instead, 5 by default (ADR-012, BG-63).
- ``BG_BOT_BUDGET``: the seconds the budgeted search of the TD 2-ply bot may think, 4 by
  default: it must be under the deadline, which a slower host lowers together with it.
- ``BG_POOL_WORKERS``: how many worker processes the bots think in; by default as many
  as the processors the server may use. A host with one processor should set 2, so that
  a quick bot is never queued behind a slow one.
- ``BG_ARENA_MATCHES``: how many exhibitions between two bots the arena holds in
  progress at once, 2 by default; 0 turns the arena off (BG-67, ADR-017).
- ``BG_ARENA_PACE``: the seconds each decision of an exhibition takes at least, so that
  a person can follow, 1.5 by default; 0 for no pacing.
- ``BG_ARENA_PAID_MATCHES``: how many of the exhibitions have a paid model playing in
  them at once, 1 by default; 0 refuses every paid exhibition.
- ``BG_ARENA_WORKERS``: how many worker processes the arena's own pool has, 2 by
  default: they start on first use, and a guest's bots never wait for them.
- ``BG_CLAUDE_KILL_SWITCH``: the initial value of the kill switch of every paid model,
  ``false`` by default; the operator's ``backgammon-bots llm off`` and ``llm on`` set it
  live in the database (BG-65).
- ``BG_CLAUDE_DIFFICULTY``: the difficulty of a Claude match that chooses none,
  ``easy``, ``medium`` (the default) or ``hard``, in any case.
- ``BG_OPENAI_KILL_SWITCH``: ``true`` turns the ChatGPT bots off, and them alone: the
  server stops offering them and a running ChatGPT match falls back to the heuristic
  bot; ``false`` by default. It is fixed at start-up; the live switch above still stops
  every paid model, ChatGPT's too (BG-84).
- ``BG_OPENAI_DIFFICULTY``: the difficulty of a ChatGPT match that chooses none, as
  ``BG_CLAUDE_DIFFICULTY``'s (the reasoning effort ``low``, ``medium`` or ``high``). The
  server seats one bot for each OpenAI model and reads no ``BG_OPENAI_MODEL``.
- ``BG_LLM_DAILY_BUDGET_USD``: the most the paid model calls of a UTC day may cost, in
  US dollars, 100 by default (the owner's €100 a day), whoever serves them; 0 turns the
  paid models off.
- ``BG_LLM_DEADLINE``: the seconds a paid model's call may take before the heuristic bot
  plays instead, 45 by default.
- ``BG_LLM_USAGE_RETENTION_DAYS``: how long the record of a paid call is kept before
  ``backgammon-bots llm clean-up`` removes it, 90 by default.

Unset and empty variables take the defaults, and unknown ``BG_`` variables are ignored.
The API keys, ``BG_ANTHROPIC_API_KEY`` and ``BG_OPENAI_API_KEY``, are not settings:
only the code that builds each provider's client reads them (ADR-014), so they never
appear in a setting, a ``repr`` or an error. The server reads no ``.env`` file: Docker
Compose does, for the containers.

>>> environ = {"BG_ENV": "development", "BG_COOKIE_SECURE": "false"}
>>> settings = Settings.from_environ(environ)
>>> settings.env, settings.cookie_secure
('development', False)
>>> settings.allowed_origins
('http://localhost:3000', 'http://127.0.0.1:3000')
>>> environ = {"BG_ALLOWED_ORIGINS": "https://Play.Example.com:443"}
>>> Settings.from_environ(environ).allowed_origins
('https://play.example.com',)
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Final, Literal, Self
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeInt,
    PositiveFloat,
    PositiveInt,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)

__all__ = [
    "DEVELOPMENT_ORIGINS",
    "ENV_PREFIX",
    "Environment",
    "Settings",
    "SettingsError",
]

ENV_PREFIX: Final = "BG_"
"""The prefix of every environment variable the server reads."""

DEVELOPMENT_ORIGINS: Final = ("http://localhost:3000", "http://127.0.0.1:3000")
"""The origins a development server allows by default: the frontend's development
server, whose proxy forwards the browser's ``Origin`` to the API."""

_HOURS_A_DAY: Final = 24

_SECRET_FIELDS: Final = frozenset({"database_url", "metrics_token"})
"""The settings whose values an error message never repeats."""

_DEFAULT_PORTS: Final = {"http": 80, "https": 443}
"""The schemes an allowed origin may have, and the port each implies."""

type Environment = Literal["development", "production"]
"""Where the server runs: on a developer's machine, or where real users reach it."""


class SettingsError(ValueError):
    """The environment holds a setting the server cannot run with."""


class Settings(BaseModel):
    """The server's settings; the defaults are those of an empty environment.

    Read them with :meth:`from_environ`. They are frozen, and they refuse insecure
    cookies outside local development.
    """

    model_config = ConfigDict(
        frozen=True, extra="ignore", use_attribute_docstrings=True
    )

    env: Environment = "production"
    """``BG_ENV``: ``production``, unless the server runs on a developer's machine."""

    log_format: Literal["json", "text"] = "json"
    """``BG_LOG_FORMAT``: ``json`` in production and ``text`` in development, unless
    told."""

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    """``BG_LOG_LEVEL``: the least severe level that is logged; ``INFO`` by default."""

    metrics_enabled: bool = False
    """``BG_METRICS_ENABLED``: whether ``GET /metrics`` serves the metrics; on in
    development and off in production, unless told."""

    metrics_token: SecretStr | None = Field(default=None, min_length=16)
    """``BG_METRICS_TOKEN``: the Bearer token ``/metrics`` needs, a secret of at least
    16 characters; none by default, which only development accepts with the metrics
    on."""

    cookie_secure: bool = True
    """``BG_COOKIE_SECURE``: whether browsers send the session cookie on HTTPS only."""

    database_url: SecretStr | None = None
    """``BG_DATABASE_URL``: the PostgreSQL database's URL, a secret; none by default."""

    allowed_origins: tuple[str, ...] = ()
    """``BG_ALLOWED_ORIGINS``: the origins whose pages may open a match's socket, each
    as ``scheme://host[:port]`` in canonical form; by default the frontend's development
    server in development, and none in production."""

    static_dir: Path | None = None
    """``BG_STATIC_DIR``: the folder of the built frontend, which the server serves
    beside the API; none by default."""

    session_lifetime_days: PositiveInt = 30
    """``BG_SESSION_LIFETIME_DAYS``: how long a session lasts from its creation or last
    extension, in whole days; 30 by default."""

    session_renewal_hours: PositiveInt = 24
    """``BG_SESSION_RENEWAL_HOURS``: how soon after its last extension a session in use
    is extended again, in whole hours, under the lifetime; 24 by default."""

    guest_retention_days: PositiveInt = 30
    """``BG_GUEST_RETENTION_DAYS``: how long after its last session expired a guest
    without a match is removed by the clean-up, in whole days; 30 by default."""

    guest_sessions_per_hour: PositiveInt = 120
    """``BG_GUEST_SESSIONS_PER_HOUR``: how many guests a client address may create in an
    hour; 120 by default."""

    bot_deadline: PositiveFloat = 5.0
    """``BG_BOT_DEADLINE``: the seconds a built-in bot may think in the pool before its
    fallback decides; 5 by default."""

    bot_budget: PositiveFloat = 4.0
    """``BG_BOT_BUDGET``: the seconds the TD 2-ply bot's search may think, under the
    deadline; 4 by default."""

    pool_workers: PositiveInt | None = None
    """``BG_POOL_WORKERS``: the worker processes the bots think in; by default one for
    each processor this process may use."""

    arena_matches: NonNegativeInt = 2
    """``BG_ARENA_MATCHES``: how many exhibitions the arena holds in progress at once;
    2 by default, and 0 turns the arena off."""

    arena_pace: float = Field(default=1.5, ge=0, allow_inf_nan=False)
    """``BG_ARENA_PACE``: the seconds each decision of an exhibition takes at least; 1.5
    by default, and 0 for none."""

    arena_paid_matches: NonNegativeInt = 1
    """``BG_ARENA_PAID_MATCHES``: how many exhibitions with a paid model the arena holds
    in progress at once; 1 by default."""

    arena_workers: PositiveInt = 2
    """``BG_ARENA_WORKERS``: the worker processes of the arena's own pool; 2 by
    default."""

    claude_kill_switch: bool = False
    """``BG_CLAUDE_KILL_SWITCH``: whether every paid model is off until the operator
    says otherwise; ``false`` by default."""

    claude_difficulty: Literal["easy", "medium", "hard"] = "medium"
    """``BG_CLAUDE_DIFFICULTY``: the difficulty of a Claude match that chooses none;
    ``medium`` by default."""

    openai_kill_switch: bool = False
    """``BG_OPENAI_KILL_SWITCH``: whether the ChatGPT bots alone are off; ``false`` by
    default."""

    openai_difficulty: Literal["easy", "medium", "hard"] = "medium"
    """``BG_OPENAI_DIFFICULTY``: the difficulty of a ChatGPT match that chooses none;
    ``medium`` by default."""

    llm_daily_budget_usd: float = Field(default=100.0, ge=0, allow_inf_nan=False)
    """``BG_LLM_DAILY_BUDGET_USD``: the most the paid calls of a UTC day may cost, in US
    dollars; 100 by default."""

    llm_deadline: float = Field(default=45.0, gt=0, allow_inf_nan=False)
    """``BG_LLM_DEADLINE``: the seconds a paid model's call may take before the
    heuristic bot plays instead; 45 by default."""

    llm_usage_retention_days: PositiveInt = 90
    """``BG_LLM_USAGE_RETENTION_DAYS``: how long the record of a paid call is kept, in
    whole days; 90 by default."""

    @model_validator(mode="before")
    @classmethod
    def _default_by_environment(cls, data: object) -> object:
        """Default the origins and the log format to the environment's, unless told.

        Development allows the frontend's development server and writes readable text;
        production allows no origin until told, and writes JSON.
        """
        if not isinstance(data, dict):
            return data
        development = data.get("env") == "development"
        defaults: dict[str, object] = {}
        if "allowed_origins" not in data:
            defaults["allowed_origins"] = DEVELOPMENT_ORIGINS if development else ()
        if "log_format" not in data:
            defaults["log_format"] = "text" if development else "json"
        if "metrics_enabled" not in data:
            defaults["metrics_enabled"] = development
        return {**data, **defaults}

    @field_validator("log_format", mode="before")
    @classmethod
    def _log_format_in_any_case(cls, value: object) -> object:
        """Read a log format in any case, as ``BG_LOG_FORMAT`` allows."""
        return value.lower() if isinstance(value, str) else value

    @field_validator("log_level", mode="before")
    @classmethod
    def _log_level_in_any_case(cls, value: object) -> object:
        """Read a log level in any case, as ``BG_LOG_LEVEL`` allows."""
        return value.upper() if isinstance(value, str) else value

    @field_validator("claude_difficulty", "openai_difficulty", mode="before")
    @classmethod
    def _difficulty_in_any_case(cls, value: object) -> object:
        """Read a difficulty in any case, as ``BG_CLAUDE_DIFFICULTY`` allows."""
        return value.lower() if isinstance(value, str) else value

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """Read a comma-separated list, ignoring spaces and empty entries."""
        if isinstance(value, str):
            return tuple(part.strip() for part in value.split(",") if part.strip())
        return value

    @field_validator("allowed_origins", mode="after")
    @classmethod
    def _canonical_origins(cls, origins: tuple[str, ...]) -> tuple[str, ...]:
        """Write each origin as browsers do, once each, in the order given."""
        return tuple(dict.fromkeys(_canonical_origin(origin) for origin in origins))

    @model_validator(mode="after")
    def _secure_cookies_outside_development(self) -> Self:
        """Refuse insecure cookies anywhere but in local development."""
        if not self.cookie_secure and self.env != "development":
            msg = (
                "BG_COOKIE_SECURE=false is only for local development: set "
                "BG_ENV=development as well, or keep secure cookies"
            )
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _metrics_are_never_open_in_production(self) -> Self:
        """Refuse metrics served to anyone outside development: they need a token."""
        if (
            self.metrics_enabled
            and self.metrics_token is None
            and (self.env != "development")
        ):
            msg = (
                "BG_METRICS_TOKEN: the metrics are served outside development only "
                "with a token (at least 16 characters), so set it, or leave "
                "BG_METRICS_ENABLED off"
            )
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _renewal_within_lifetime(self) -> Self:
        """Refuse a renewal interval that would never come before the session ends."""
        if self.session_renewal_hours >= self.session_lifetime_days * _HOURS_A_DAY:
            msg = (
                "BG_SESSION_RENEWAL_HOURS must be shorter than "
                f"BG_SESSION_LIFETIME_DAYS: {self.session_renewal_hours} hours is not "
                f"under {self.session_lifetime_days} days"
            )
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _budget_within_deadline(self) -> Self:
        """Refuse a search budget that the deadline would cut off."""
        if self.bot_budget >= self.bot_deadline:
            msg = (
                "BG_BOT_BUDGET must be shorter than BG_BOT_DEADLINE: "
                f"{self.bot_budget} s is not under {self.bot_deadline} s"
            )
            raise ValueError(msg)
        return self

    @classmethod
    def from_environ(cls, environ: Mapping[str, str]) -> Self:
        """Read the settings from environment variables.

        :param environ: The variables, such as :data:`os.environ`; only those whose
            name starts with ``BG_`` and whose value is not empty count.
        :return: The settings.
        :raises SettingsError: If a value is not valid; the message names the variable.
        """
        values = {
            name.removeprefix(ENV_PREFIX).lower(): value
            for name, value in environ.items()
            if name.startswith(ENV_PREFIX) and value
        }
        try:
            return cls.model_validate(values)
        except ValidationError as error:
            raise SettingsError(_describe(error, values)) from error


def _canonical_origin(origin: str) -> str:
    """Return ``origin`` as a browser writes it in its ``Origin`` header.

    The scheme and the host are lower-case, the scheme's default port is left out, and
    an IPv6 host keeps its brackets.

    :param origin: ``http`` or ``https``, a host in ASCII, an optional port, and nothing
        else.
    :raises ValueError: If ``origin`` is anything else.
    """
    parts = urlsplit(origin)
    try:
        port = parts.port
    except ValueError:
        raise _not_an_origin(origin) from None
    host = parts.hostname
    if (
        parts.scheme not in _DEFAULT_PORTS
        or not host
        or not host.isascii()
        or parts.username is not None
        or parts.path
        or parts.query
        or parts.fragment
    ):
        raise _not_an_origin(origin)
    if ":" in host:
        host = f"[{host}]"
    if port is None or port == _DEFAULT_PORTS[parts.scheme]:
        return f"{parts.scheme}://{host}"
    return f"{parts.scheme}://{host}:{port}"


def _not_an_origin(origin: str) -> ValueError:
    """Return the error that says how to write an origin."""
    return ValueError(
        f"{origin!r} is not an origin: write it as scheme://host[:port], with http or "
        "https and an ASCII host, such as https://play.example.com"
    )


def _describe(error: ValidationError, values: Mapping[str, str]) -> str:
    """Say what is wrong with the settings, in the words of their variables.

    A secret's value is never repeated: it may be a real one, mistyped.
    """
    problems: list[str] = []
    for detail in error.errors():
        if detail["loc"]:
            field = str(detail["loc"][0])
            variable = f"{ENV_PREFIX}{field.upper()}: {detail['msg']}"
            if field in _SECRET_FIELDS:
                problems.append(variable)
            else:
                problems.append(f"{variable} (got {values.get(field)!r})")
        else:
            problems.append(str(detail.get("ctx", {}).get("error", detail["msg"])))
    return "the server cannot run with these settings: " + "; ".join(problems)
