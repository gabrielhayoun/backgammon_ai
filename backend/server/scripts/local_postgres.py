"""A development PostgreSQL on this machine, with no Docker (BG-85).

``make db-local-up`` starts it, ``make db-local-down`` stops it and ``make
db-local-url`` prints the ``BG_DATABASE_URL`` that points the server and the migrations
at it. It runs the PostgreSQL programs on the ``PATH`` (``initdb`` and ``pg_ctl``), so
whatever the developer installed will do: Homebrew's ``postgresql@17``, a distribution's
package, Postgres.app::

    python local_postgres.py up      # create the data folder if needed, start, wait
    python local_postgres.py down    # stop it; the data stays
    python local_postgres.py url     # the BG_DATABASE_URL, and nothing else
    python local_postgres.py status

What it sets up, and why:

- the data folder is ``.local/postgres`` of the repository, which git ignores, so a
  checkout, or a git worktree, has a database of its own;
- it listens on ``127.0.0.1`` and nowhere else, on port :data:`DEFAULT_PORT` (55440;
  ``BG_LOCAL_DB_PORT`` changes it): not PostgreSQL's 5432, not ``make db-up``'s 55432;
- it uses TCP only: ``unix_socket_directories`` is empty, because a socket's path must
  fit in 103 bytes and a worktree's path may not;
- authentication is ``trust``, for the local user ``backgammon``, as its address is
  the loopback and the data is development data. There is no password to keep;
- it touches only its own data folder. ``down`` stops the server of that folder and no
  other, so a PostgreSQL that runs elsewhere, on any port, is never stopped.

``BG_PG_BIN`` names the folder of the programs when they are not on the ``PATH``, as
with Homebrew's keg-only ``postgresql@17`` or Debian's ``/usr/lib/postgresql/17/bin``.
"""

import os
import shutil
import socket
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Final

import psycopg
from psycopg import sql

__all__ = [
    "DEFAULT_PORT",
    "LocalPostgres",
    "MissingPostgresError",
    "PortInUseError",
    "find_program",
    "main",
]

DEFAULT_PORT: Final = 55440
"""The port of the development database: it clashes with PostgreSQL's own 5432, with
``make db-up``'s 55432 and with nothing else the repository starts."""

USER: Final = "backgammon"
"""The database's superuser, who is also the name of the database."""

LOWEST_PORT: Final = 1024
"""The lowest port a program may take without privilege."""

HIGHEST_PORT: Final = 65535
"""The highest port there is."""

DATABASE: Final = USER
"""The development database, which ``up`` creates."""

REPOSITORY: Final = Path(__file__).resolve().parents[3]
"""The repository's root: ``backend/server/scripts/`` is three folders below it."""

DATA_DIR: Final = REPOSITORY / ".local" / "postgres"
"""The data folder, which ``.gitignore`` lists."""

INSTALL_HINT: Final = (
    "PostgreSQL is not installed, or its programs are not on the PATH. Install it:\n"
    "  macOS:           brew install postgresql@17\n"
    "  Debian, Ubuntu:  sudo apt install postgresql\n"
    "Homebrew's version is keg-only and Debian's programs are off the PATH: name their "
    "folder with BG_PG_BIN,\nas in BG_PG_BIN=$(brew --prefix postgresql@17)/bin "
    "make db-local-up"
)
"""What to do when ``initdb`` or ``pg_ctl`` cannot be found."""


class MissingPostgresError(RuntimeError):
    """A PostgreSQL program is not installed, or not where it was looked for."""


class PortInUseError(RuntimeError):
    """Something other than this folder's server listens on the port."""


def find_program(
    name: str,
    environ: Mapping[str, str],
    which: Callable[[str], str | None] = shutil.which,
) -> str:
    """Find a PostgreSQL program: in ``BG_PG_BIN`` if it is set, else on the ``PATH``.

    :param name: The program, such as ``pg_ctl``.
    :param environ: The environment, for ``BG_PG_BIN``.
    :param which: Looks a name up on the ``PATH``; ``shutil.which`` by default.
    :raises MissingPostgresError: If it is not there; the message says how to install.
    """
    folder = environ.get("BG_PG_BIN", "").strip()
    found = str(Path(folder) / name) if folder else which(name)
    if found is None or not Path(found).is_file():
        raise MissingPostgresError(f"{name} was not found.\n{INSTALL_HINT}")
    return found


def listening(port: int) -> bool:
    """Tell whether something accepts connections on ``127.0.0.1:port``."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", port)) == 0


class LocalPostgres:
    """A PostgreSQL server in one data folder, on the loopback, over TCP only.

    :param data_dir: The folder of the server's files; it is created by :meth:`up`.
    :param port: The TCP port it listens on, on ``127.0.0.1``.
    :param environ: The environment, for ``BG_PG_BIN``; the process's by default.
    """

    def __init__(
        self,
        data_dir: Path = DATA_DIR,
        port: int = DEFAULT_PORT,
        environ: Mapping[str, str] | None = None,
    ) -> None:
        """Remember where the server lives; start nothing."""
        self._data_dir = data_dir
        self._port = port
        self._environ = os.environ if environ is None else environ

    @property
    def data_dir(self) -> Path:
        """The folder of the server's files."""
        return self._data_dir

    @property
    def port(self) -> int:
        """The TCP port on ``127.0.0.1``."""
        return self._port

    @property
    def url(self) -> str:
        """The ``BG_DATABASE_URL`` of the development database."""
        return f"postgresql://{USER}@127.0.0.1:{self._port}/{DATABASE}"

    @property
    def maintenance_url(self) -> str:
        """The URL of the maintenance database, which ``BG_TEST_DATABASE_URL`` takes."""
        return f"postgresql://{USER}@127.0.0.1:{self._port}/postgres"

    @property
    def server_options(self) -> str:
        """The options of ``postgres``: the loopback and a port, and no Unix socket."""
        return (
            f"-c listen_addresses=127.0.0.1 -c port={self._port} "
            "-c unix_socket_directories="
        )

    def up(self) -> bool:
        """Create the data folder if it is new, start the server and the database.

        :return: Whether the server was started now; False if it already ran.
        :raises MissingPostgresError: If ``initdb`` or ``pg_ctl`` is not installed.
        :raises PortInUseError: If another program listens on the port.
        :raises subprocess.CalledProcessError: If PostgreSQL itself fails; its own
            message is on the error output, and the server's log is in the data folder.
        """
        initdb = find_program("initdb", self._environ)
        pg_ctl = find_program("pg_ctl", self._environ)
        if not (self._data_dir / "PG_VERSION").is_file():
            self._data_dir.parent.mkdir(parents=True, exist_ok=True)
            self._run(
                initdb,
                f"--pgdata={self._data_dir}",
                f"--username={USER}",
                "--auth=trust",
                "--encoding=UTF8",
                "--no-instructions",
            )
        started = not self._running(pg_ctl)
        if started:
            if listening(self._port):
                msg = (
                    f"port {self._port} is taken by another program; "
                    "BG_LOCAL_DB_PORT chooses another"
                )
                raise PortInUseError(msg)
            self._run(
                pg_ctl,
                f"--pgdata={self._data_dir}",
                f"--log={self._data_dir / 'server.log'}",
                f"--options={self.server_options}",
                "--wait",
                "--timeout=60",
                "start",
            )
        self._create_database()
        return started

    def down(self) -> bool:
        """Stop this folder's server, and only it; the data stays.

        :return: Whether a server was stopped; False if none ran here.
        :raises MissingPostgresError: If ``pg_ctl`` is not installed and a data folder
            exists.
        """
        if not (self._data_dir / "PG_VERSION").is_file():
            return False
        pg_ctl = find_program("pg_ctl", self._environ)
        if not self._running(pg_ctl):
            return False
        self._run(pg_ctl, f"--pgdata={self._data_dir}", "--mode=fast", "--wait", "stop")
        return True

    def status(self) -> str:
        """Say whether the server runs, in a line."""
        if not (self._data_dir / "PG_VERSION").is_file():
            return f"No database yet: make db-local-up creates it in {self._data_dir}"
        try:
            pg_ctl = find_program("pg_ctl", self._environ)
        except MissingPostgresError as error:
            return str(error)
        if self._running(pg_ctl):
            return f"PostgreSQL runs on 127.0.0.1:{self._port}: {self.url}"
        return f"PostgreSQL is stopped; its data is in {self._data_dir}"

    def _running(self, pg_ctl: str) -> bool:
        """Tell whether a server runs in this folder: ``pg_ctl status`` exits 0."""
        done = subprocess.run(  # noqa: S603 - a program found on the PATH, a list of args
            [pg_ctl, f"--pgdata={self._data_dir}", "status"],
            capture_output=True,
            check=False,
        )
        return done.returncode == 0

    @staticmethod
    def _run(*command: str) -> None:
        """Run a PostgreSQL program, showing its output; raise if it fails."""
        subprocess.run(command, check=True)  # noqa: S603 - a program from find_program

    def _create_database(self) -> None:
        """Create the development database, unless it exists."""
        with psycopg.connect(self.maintenance_url, autocommit=True) as connection:
            found = connection.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", (DATABASE,)
            ).fetchone()
            if found is None:
                connection.execute(
                    sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DATABASE))
                )


def _port(environ: Mapping[str, str]) -> int:
    """Read ``BG_LOCAL_DB_PORT``, or take the default."""
    text = environ.get("BG_LOCAL_DB_PORT", "").strip()
    if not text:
        return DEFAULT_PORT
    if not text.isdigit() or not LOWEST_PORT <= int(text) <= HIGHEST_PORT:
        msg = "BG_LOCAL_DB_PORT is a port number from 1024 to 65535"
        raise ValueError(msg)
    return int(text)


def _up_message(server: LocalPostgres, *, started: bool) -> str:
    """Say that the server is up, and how to point the server and the tests at it."""
    state = "is up" if started else "was already up"
    return (
        f"PostgreSQL {state} on 127.0.0.1:{server.port}, over TCP only "
        f"(data in {server.data_dir}). Point the server and the migrations at it:\n"
        f"  export BG_DATABASE_URL={server.url}\n"
        "and the PostgreSQL tests, which make and drop their own databases:\n"
        f"  export BG_TEST_DATABASE_URL={server.maintenance_url}"
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run ``up``, ``down``, ``url`` or ``status``; see the module's docstring.

    :param argv: The arguments after the program's name; the process's by default.
    :return: The exit status: 0 done, 1 refused or failed, 2 a usage error.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1 or args[0] not in {"up", "down", "url", "status"}:
        print("usage: local_postgres.py up | down | url | status", file=sys.stderr)
        return 2
    try:
        server = LocalPostgres(port=_port(os.environ))
        match args[0]:
            case "url":
                print(server.url)
            case "status":
                print(server.status())
            case "up":
                print(_up_message(server, started=server.up()))
            case _:
                print(
                    "PostgreSQL stopped; its data stays."
                    if server.down()
                    else "No PostgreSQL of this folder was running."
                )
    except (MissingPostgresError, PortInUseError, ValueError) as error:
        print(f"local_postgres: {error}", file=sys.stderr)
        return 1
    except (subprocess.CalledProcessError, psycopg.Error) as error:
        print(f"local_postgres: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
