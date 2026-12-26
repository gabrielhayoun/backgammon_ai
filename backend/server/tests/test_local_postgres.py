"""The development PostgreSQL that runs with no Docker (BG-85).

The logic that does not need PostgreSQL (the URLs, the options, finding the programs,
the messages) is tested with fakes; the rest starts a real server in a temporary folder
on a free port, and is skipped where ``initdb`` and ``pg_ctl`` are not installed.
"""

import shutil
import socket
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from local_postgres import (
    DATA_DIR,
    DEFAULT_PORT,
    INSTALL_HINT,
    REPOSITORY,
    LocalPostgres,
    MissingPostgresError,
    PortInUseError,
    find_program,
    listening,
    main,
)
from scratch_database import migrate

INSTALLED = shutil.which("initdb") is not None and shutil.which("pg_ctl") is not None
needs_postgres = pytest.mark.skipif(
    not INSTALLED, reason="initdb and pg_ctl are not on the PATH (BG_PG_BIN?)"
)


def free_port() -> int:
    """Ask the operating system for a port that nothing uses."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


# --- what needs no PostgreSQL ------------------------------------------------------


def test_the_default_port_clashes_with_no_other_the_project_uses() -> None:
    assert DEFAULT_PORT not in {5432, 55432, 55499, 8000, 8001, 3000, 3100}


def test_the_data_lives_in_the_repository_where_git_ignores_it() -> None:
    assert DATA_DIR == REPOSITORY / ".local" / "postgres"
    ignored = (REPOSITORY / ".gitignore").read_text().splitlines()
    assert "/.local/" in ignored


def test_the_urls_name_the_loopback_the_port_and_no_password(tmp_path: Path) -> None:
    server = LocalPostgres(tmp_path, port=55123)

    assert server.url == "postgresql://backgammon@127.0.0.1:55123/backgammon"
    assert server.maintenance_url == "postgresql://backgammon@127.0.0.1:55123/postgres"


def test_the_server_listens_on_the_loopback_over_tcp_only(tmp_path: Path) -> None:
    options = LocalPostgres(tmp_path, port=55123).server_options

    assert "listen_addresses=127.0.0.1" in options
    assert "port=55123" in options
    assert options.endswith("unix_socket_directories=")


def test_a_program_is_looked_up_on_the_path() -> None:
    found = find_program("pg_ctl", {}, which=lambda _: __file__)

    assert found == __file__


def test_bg_pg_bin_names_the_folder_of_the_programs(tmp_path: Path) -> None:
    (tmp_path / "initdb").write_text("")

    found = find_program("initdb", {"BG_PG_BIN": str(tmp_path)}, which=lambda _: None)

    assert found == str(tmp_path / "initdb")


@pytest.mark.parametrize("environ", [{}, {"BG_PG_BIN": "/nowhere/at/all"}])
def test_a_missing_program_says_how_to_install_postgresql(
    environ: dict[str, str],
) -> None:
    with pytest.raises(MissingPostgresError) as raised:
        find_program("initdb", environ, which=lambda _: None)

    message = str(raised.value)
    assert "initdb was not found" in message
    assert INSTALL_HINT in message
    assert "brew install postgresql@17" in message
    assert "BG_PG_BIN" in message


def test_stopping_with_no_data_folder_does_nothing_and_needs_no_program(
    tmp_path: Path,
) -> None:
    server = LocalPostgres(tmp_path / "none", environ={"BG_PG_BIN": "/nowhere"})

    assert server.down() is False
    assert "make db-local-up creates it" in server.status()


def test_starting_without_postgresql_installed_changes_nothing(tmp_path: Path) -> None:
    server = LocalPostgres(tmp_path / "data", environ={"BG_PG_BIN": "/nowhere"})

    with pytest.raises(MissingPostgresError):
        server.up()

    assert not (tmp_path / "data").exists()


def test_the_commands_url_prints_only_the_url(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BG_LOCAL_DB_PORT", "55123")

    assert main(["url"]) == 0

    assert capsys.readouterr().out == (
        "postgresql://backgammon@127.0.0.1:55123/backgammon\n"
    )


@pytest.mark.parametrize("port", ["abc", "80", "70000", "-1"])
def test_a_port_that_is_not_one_is_refused(
    port: str, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BG_LOCAL_DB_PORT", port)

    assert main(["url"]) == 1
    assert "BG_LOCAL_DB_PORT" in capsys.readouterr().err


@pytest.mark.parametrize("args", [[], ["start"], ["up", "down"]])
def test_the_command_explains_its_usage(
    args: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(args) == 2
    assert "usage" in capsys.readouterr().err


def test_the_command_reports_missing_programs_and_exits_one(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("BG_PG_BIN", str(tmp_path))

    assert main(["up"]) == 1
    assert "brew install" in capsys.readouterr().err


def test_a_listener_is_seen_on_its_port() -> None:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        assert listening(int(listener.getsockname()[1]))
    assert not listening(free_port())


# --- a real server ------------------------------------------------------------------


@pytest.fixture
def server(tmp_path: Path) -> Iterator[LocalPostgres]:
    """A server in a temporary folder, on a free port, stopped at the end."""
    local = LocalPostgres(tmp_path / "data", port=free_port())
    try:
        yield local
    finally:
        local.down()


@needs_postgres
def test_it_starts_serves_the_database_over_tcp_and_stops(
    server: LocalPostgres,
) -> None:
    assert server.up() is True

    with psycopg.connect(server.url) as connection:
        user = connection.execute("SELECT current_user").fetchone()
        sockets = connection.execute("SHOW unix_socket_directories").fetchone()
        listening_on = connection.execute("SHOW listen_addresses").fetchone()
    assert user == ("backgammon",)
    assert sockets == ("",)
    assert listening_on == ("127.0.0.1",)
    assert not list(server.data_dir.glob(".s.PGSQL.*"))
    assert "runs on" in server.status()

    assert server.down() is True

    assert not listening(server.port)
    assert "is stopped" in server.status()
    assert server.down() is False


@needs_postgres
def test_starting_again_finds_it_up_and_keeps_the_data(server: LocalPostgres) -> None:
    server.up()
    with psycopg.connect(server.url, autocommit=True) as connection:
        connection.execute("CREATE TABLE kept (n integer)")
        connection.execute("INSERT INTO kept VALUES (7)")

    assert server.up() is False
    server.down()
    assert server.up() is True

    with psycopg.connect(server.url) as connection:
        assert connection.execute("SELECT n FROM kept").fetchone() == (7,)


@needs_postgres
def test_another_program_on_the_port_stops_the_start_before_it_begins(
    tmp_path: Path,
) -> None:
    with socket.socket() as squatter:
        squatter.bind(("127.0.0.1", 0))
        squatter.listen()
        port = int(squatter.getsockname()[1])
        server = LocalPostgres(tmp_path / "data", port=port)

        with pytest.raises(PortInUseError, match="BG_LOCAL_DB_PORT"):
            server.up()

        assert server.down() is False


@needs_postgres
def test_the_database_can_be_migrated(server: LocalPostgres) -> None:
    server.up()

    migrate(server.url)

    with psycopg.connect(server.url) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()
