"""The server's settings: the bot's token and the platform's address (BG-61).

Like the platform's own, they come from variables of the process's environment, and an
unset or empty one takes its default. The token has no default: it is the operator's to
issue (``backgammon-bots issue``) and the one secret the server holds, so it stays out
of the ``repr`` and, with it, out of every log line and error.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

from backgammon_mcp.errors import ConfigurationError

__all__ = ["DEFAULT_SERVER_URL", "Settings", "read_settings"]

DEFAULT_SERVER_URL: Final = "http://localhost:8000"
"""Where the platform runs on a developer's machine (``make api``)."""

_TOKEN: Final = "BG_BOT_TOKEN"  # noqa: S105 (the variable's name, not a secret)
_URL: Final = "BG_SERVER_URL"


@dataclass(frozen=True, slots=True)
class Settings:
    """What the server needs to reach the Bot API.

    :param server_url: The platform's address, such as ``http://localhost:8000``.
    :param token: The bot token the operator issued; never shown.
    """

    server_url: str
    token: str = field(repr=False)


def read_settings(environ: Mapping[str, str]) -> Settings:
    """Read the settings from an environment.

    :param environ: The variables, normally ``os.environ``.
    :raises ConfigurationError: If ``BG_BOT_TOKEN`` is unset or empty; the message says
        where a token comes from and never shows one.
    """
    token = environ.get(_TOKEN, "")
    if not token:
        msg = (
            f"{_TOKEN} is not set: set it to the bot token the operator issued with "
            "`backgammon-bots issue`"
        )
        raise ConfigurationError(msg)
    return Settings(server_url=environ.get(_URL) or DEFAULT_SERVER_URL, token=token)
