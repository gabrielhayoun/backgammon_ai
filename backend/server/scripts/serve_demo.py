"""Serve the real application with seeded dice for the README's demo (BG-79).

``frontend/scripts/readme-assets.ts`` starts this script, and a Playwright spec plays
the demo against it, so that the animated image of the README is made by the product
itself. It is the composition root's application
(:func:`~backgammon_server.main.build_application`, the same use cases, match sessions,
process pool and bots a production server has), with the differences that make a demo
the same every time, which a production setting must never offer:

- the dice are seeded (``--seed``): the same rolls, in the same order, on every run;
- the guest's id is the same on every run, so that its name (``Guest 7F31``) is too;
- the clock starts on a fixed day, :data:`DAY`, so that the dates a page shows do not
  depend on the day the assets are made;
- the data stays in memory, which production would refuse.

The settings are the environment's ``BG_`` variables, as ever: the caller passes
``BG_STATIC_DIR`` (the production build of the frontend), ``BG_ARENA_PACE`` and
``BG_ALLOWED_ORIGINS``. A key for a paid model is never read: this script removes it
from the settings, so that the demo cannot call one. The server stops when its standard
input is closed, and shuts the application down as the real lifespan does.
"""

import argparse
import os
import sys
import threading
import time
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    import uvicorn

    from backgammon_server.application import (
        BotTokenId,
        CmdId,
        MatchId,
        SessionId,
        UserId,
    )

HOST: Final = "127.0.0.1"

DAY: Final = datetime(2026, 12, 26, 10, 0, tzinfo=UTC)
"""The instant at which the demo's clock starts; it then runs at the real speed."""

GUEST_FIRST: Final = 0x7F31
"""The number behind the first guest's name: ``Guest 7F31``, then ``Guest 7F32``."""

SECRETS: Final = ("BG_ANTHROPIC_API_KEY", "BG_OPENAI_API_KEY", "BG_DATABASE_URL")
"""The settings that would make the demo call a paid model or keep its data."""


class DemoClock:
    """A clock that starts on :data:`DAY` and then runs at the speed of the real one."""

    def __init__(self) -> None:
        """Remember when the demo started."""
        self._started = time.monotonic()

    def now(self) -> datetime:
        """Return :data:`DAY` plus the time since the clock was made, in UTC."""
        return DAY + timedelta(seconds=time.monotonic() - self._started)


class DemoIds:
    """Ids with a guest and a match that are the same on every run.

    What nobody can see on a page, and what must stay unguessable in a real server (a
    session, a bot token, a command), is drawn as it is there.
    """

    def __init__(self) -> None:
        """Start counting."""
        from backgammon_server.infrastructure.ids import (  # noqa: PLC0415
            RandomIdSource,
        )

        self._random = RandomIdSource()
        self._guests = 0
        self._matches = 0

    def new_user_id(self) -> "UserId":
        """Return the next guest's id; its name ends with its last four digits."""
        from backgammon_server.application import UserId  # noqa: PLC0415

        number = GUEST_FIRST + self._guests
        self._guests += 1
        return UserId(f"guest-{number:04x}")

    def new_match_id(self) -> "MatchId":
        """Return the next match's id: a UUID that counts."""
        from backgammon_server.application import MatchId  # noqa: PLC0415

        self._matches += 1
        return MatchId(str(uuid.UUID(int=self._matches)))

    def new_session_id(self) -> "SessionId":
        """Return a random session id."""
        return self._random.new_session_id()

    def new_bot_token_id(self) -> "BotTokenId":
        """Return a random bot token id."""
        return self._random.new_bot_token_id()

    def new_cmd_id(self) -> "CmdId":
        """Return a command id, as the real source does."""
        return self._random.new_cmd_id()


def parse_arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    """Read the command line."""
    parser = argparse.ArgumentParser(description="Serve the app for the README demo.")
    parser.add_argument("--port", type=int, required=True, help="the loopback port")
    parser.add_argument("--seed", type=int, default=1, help="the seed of the dice")
    return parser.parse_args(argv)


def stop_when_stdin_closes(server: "uvicorn.Server") -> None:
    """Block until standard input ends, then ask the server to exit."""
    sys.stdin.read()
    server.should_exit = True


def main(argv: Sequence[str] | None = None) -> int:
    """Serve until standard input is closed; the exit status is 0.

    The server's modules are imported here, not at the top: the process pool spawns
    its workers from this script's module, so a heavy import at the top would be paid
    again, in memory, by each worker.
    """
    import uvicorn  # noqa: PLC0415 (see above)

    from backgammon_server.infrastructure.dice import (  # noqa: PLC0415
        SeededDiceSource,
    )
    from backgammon_server.infrastructure.logs import (  # noqa: PLC0415
        configure_logging,
    )
    from backgammon_server.infrastructure.memory import (  # noqa: PLC0415
        InMemoryDatabase,
    )
    from backgammon_server.infrastructure.settings import Settings  # noqa: PLC0415
    from backgammon_server.main import (  # noqa: PLC0415
        build_application,
        create_app,
    )

    arguments = parse_arguments(argv)
    environ = {name: value for name, value in os.environ.items() if name not in SECRETS}
    settings = Settings.from_environ(environ)
    configure_logging(settings, environ=environ)
    application = build_application(
        database=InMemoryDatabase(),
        dice=SeededDiceSource(arguments.seed),
        clock=DemoClock(),
        ids=DemoIds(),
        settings=settings,
    )
    app = create_app(environ, application=application)
    config = uvicorn.Config(
        app,
        host=HOST,
        port=arguments.port,
        log_config=None,
        access_log=False,
        lifespan="on",
    )
    server = uvicorn.Server(config)
    threading.Thread(target=stop_when_stdin_closes, args=(server,), daemon=True).start()
    server.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
