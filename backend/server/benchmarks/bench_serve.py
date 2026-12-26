"""Serve the real application for the server benchmark, and stop when told to (BG-75).

``bench_process.serving`` starts this script as a process of its own, so that the
benchmark can read the server's resident memory and its workers'. It is the composition
root's application (:func:`~backgammon_server.main.build_application`, the same use
cases, match sessions, buses, process pools and metrics a production server has) with
two differences, which a benchmark needs and a production setting must never offer:

- the dice are seeded (``--seed``), so that a run's rolls are the same every time;
- when ``BG_DATABASE_URL`` is not set, the data stays in memory, which production would
  refuse.

The settings are the environment's ``BG_`` variables, as ever. The server writes its
logs as production does (JSON, ``INFO``): their cost is part of the server's cost. It
stops when its standard input is closed, which is how the benchmark ends it, and shuts
the application down as the real lifespan does.
"""

import argparse
import os
import sys
import threading
from collections.abc import Sequence
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    import uvicorn

HOST: Final = "127.0.0.1"


def parse_arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    """Read the command line."""
    parser = argparse.ArgumentParser(description="Serve the app for the benchmark.")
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
    again, in memory, by each worker, which a real server's workers do not.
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
        database_for,
    )

    arguments = parse_arguments(argv)
    environ = os.environ
    settings = Settings.from_environ(environ)
    configure_logging(settings, environ=environ)
    database = (
        InMemoryDatabase() if settings.database_url is None else database_for(settings)
    )
    application = build_application(
        database=database, dice=SeededDiceSource(arguments.seed), settings=settings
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
