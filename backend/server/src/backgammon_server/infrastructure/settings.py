"""The server's settings, read from environment variables with the ``BG_`` prefix.

The composition root reads them once, when uvicorn builds the app
(:func:`backgammon_server.main.create_app`), and hands each part to what needs it. M2
has two settings:

- ``BG_ENV``: ``production`` (the default) or ``development``;
- ``BG_COOKIE_SECURE``: whether the session cookie carries the ``Secure`` attribute,
  ``true`` by default. Some browsers refuse a Secure cookie over ``http://localhost``,
  so local development may turn it off, and only local development: production
  refuses ``false``.

Unset and empty variables take the defaults, and unknown ``BG_`` variables are ignored,
so the ones later tickets read (``BG_DATABASE_URL``, ``BG_ANTHROPIC_API_KEY``) may be
set already. The server reads no ``.env`` file: Docker Compose does, for the containers.

>>> environ = {"BG_ENV": "development", "BG_COOKIE_SECURE": "false"}
>>> settings = Settings.from_environ(environ)
>>> settings.env, settings.cookie_secure
('development', False)
"""

from collections.abc import Mapping
from typing import Final, Literal, Self

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

__all__ = ["ENV_PREFIX", "Environment", "Settings", "SettingsError"]

ENV_PREFIX: Final = "BG_"
"""The prefix of every environment variable the server reads."""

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

    cookie_secure: bool = True
    """``BG_COOKIE_SECURE``: whether browsers send the session cookie on HTTPS only."""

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


def _describe(error: ValidationError, values: Mapping[str, str]) -> str:
    """Say what is wrong with the settings, in the words of their variables."""
    problems: list[str] = []
    for detail in error.errors():
        if detail["loc"]:
            field = str(detail["loc"][0])
            got = values.get(field)
            problems.append(
                f"{ENV_PREFIX}{field.upper()}: {detail['msg']} (got {got!r})"
            )
        else:
            problems.append(str(detail.get("ctx", {}).get("error", detail["msg"])))
    return "the server cannot run with these settings: " + "; ".join(problems)
