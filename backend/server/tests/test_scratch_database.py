"""Scratch databases on an existing PostgreSQL server, with no Docker (BG-85).

``BG_TEST_DATABASE_URL`` makes the server's tests create their databases on a server
that runs already, and the native browser suite does the same through
``scratch_database``. The rule under test is that only what these create is ever
dropped, and that the URL, a secret, is never in a message. The tests that need a
server use the session's own, container or native, as the "existing server".
"""

import psycopg
import pytest
from scratch_database import (
    ADMIN_URL,
    create_database,
    create_migrated_database,
    drop_database,
    is_scratch_name,
    main,
    redacted,
    scratch_name,
    with_database,
)
from server_postgres import NATIVE_URL, POSTGRES, PostgresServer

CANARY = "canary-password-4f1b"
"""A password that must never be printed: planted in every URL that is rejected."""

NOBODY_HOME = f"postgresql://backgammon:{CANARY}@127.0.0.1:1/postgres"
"""A server that is not there: port 1 refuses the connection at once."""


def databases(admin_url: str) -> set[str]:
    """List the databases of the server that ``admin_url`` reaches."""
    with psycopg.connect(with_database(admin_url, "postgres"), autocommit=True) as c:
        return {row[0] for row in c.execute("SELECT datname FROM pg_database")}


@pytest.fixture
def admin_url() -> str:
    """The maintenance database of the session's PostgreSQL."""
    return POSTGRES.maintenance_url()


# --- the names -------------------------------------------------------------------


def test_a_scratch_name_carries_its_prefix_and_its_process() -> None:
    assert scratch_name("bg_test_", 4242, "template") == "bg_test_4242_template"
    assert scratch_name("bg_e2e_", 7, 3) == "bg_e2e_7_3"


def test_a_scratch_name_with_another_prefix_is_refused() -> None:
    with pytest.raises(ValueError, match="bg_test_"):
        scratch_name("backgammon_", 1, 1)


@pytest.mark.parametrize("name", ["bg_test_1_2", "bg_e2e_99_ab12", "bg_test_x"])
def test_the_names_it_makes_are_scratch_names(name: str) -> None:
    assert is_scratch_name(name)


@pytest.mark.parametrize(
    "name",
    ["", "postgres", "template1", "backgammon", "bg72_e2e", "bg_test_", "xbg_test_1"],
)
def test_no_other_database_is_a_scratch_name(name: str) -> None:
    assert not is_scratch_name(name)


@pytest.mark.parametrize("scheme", ["postgresql", "postgres", "postgresql+psycopg"])
def test_another_database_keeps_the_server_and_the_credentials(scheme: str) -> None:
    url = with_database(f"{scheme}://me:p%40ss@127.0.0.1:5544/postgres", "bg_test_1_1")

    assert url == "postgresql://me:p%40ss@127.0.0.1:5544/bg_test_1_1"


def test_an_unreadable_url_is_refused_without_being_echoed() -> None:
    with pytest.raises(ValueError, match="cannot be read") as raised:
        with_database(f"not a url {CANARY}", "bg_test_1_1")

    assert CANARY not in str(raised.value)


def test_a_url_is_redacted_for_a_message() -> None:
    shown = redacted(f"postgresql://me:{CANARY}@127.0.0.1:5432/postgres")

    assert CANARY not in shown
    assert "127.0.0.1:5432" in shown
    assert CANARY not in redacted(f"not a url {CANARY}")


# --- nothing else is touched -------------------------------------------------------


@pytest.mark.parametrize("name", ["postgres", "backgammon", "bg_test_"])
def test_only_a_scratch_database_is_dropped_and_before_connecting(name: str) -> None:
    with pytest.raises(ValueError, match="only a scratch database"):
        drop_database(NOBODY_HOME, name)


@pytest.mark.parametrize(
    ("name", "template"), [("backgammon", None), ("bg_test_1_1", "postgres")]
)
def test_only_a_scratch_database_is_created_or_copied(
    name: str, template: str | None
) -> None:
    with pytest.raises(ValueError, match="only a scratch database"):
        create_database(NOBODY_HOME, name, template=template)


# --- on a real server ---------------------------------------------------------------


def test_a_migrated_database_is_made_and_dropped(admin_url: str) -> None:
    name = scratch_name("bg_e2e_", 4242, "made")

    url = create_migrated_database(admin_url, name)
    try:
        assert name in databases(admin_url)
        with psycopg.connect(url) as connection:
            revision = connection.execute("SELECT version_num FROM alembic_version")
            assert revision.fetchone() is not None
    finally:
        drop_database(admin_url, name)

    assert name not in databases(admin_url)


def test_dropping_a_database_that_is_not_there_is_fine(admin_url: str) -> None:
    drop_database(admin_url, scratch_name("bg_e2e_", 4242, "never-made"))


def test_the_command_makes_a_database_and_drops_it_by_name(
    admin_url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["create"], {ADMIN_URL: admin_url}) == 0
    url = capsys.readouterr().out.strip()
    name = url.rsplit("/", 1)[1]

    assert is_scratch_name(name)
    assert name in databases(admin_url)
    assert main(["drop", name], {ADMIN_URL: admin_url}) == 0
    assert name not in databases(admin_url)


def test_the_command_refuses_to_drop_a_database_that_is_not_a_scratch_one(
    admin_url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    other = POSTGRES.database(migrated=False)
    name = other.rsplit("/", 1)[1]
    try:
        # Made by the session's server under its own scratch name; "postgres" is not.
        assert main(["drop", "postgres"], {ADMIN_URL: admin_url}) == 1
        assert "only a scratch database" in capsys.readouterr().err
        assert "postgres" in databases(admin_url)
        assert name in databases(admin_url)
    finally:
        POSTGRES.drop(other)


def test_the_command_reports_a_missing_server_without_its_password(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["create"], {ADMIN_URL: NOBODY_HOME}) == 1

    shown = capsys.readouterr()
    assert CANARY not in shown.out + shown.err
    assert "127.0.0.1:1" in shown.err


@pytest.mark.parametrize("args", [[], ["create", "extra"], ["drop"], ["wipe", "name"]])
def test_the_command_explains_its_usage(
    args: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(args, {ADMIN_URL: NOBODY_HOME}) == 2
    assert "usage" in capsys.readouterr().err


def test_the_command_needs_the_server_in_the_environment_not_on_the_line(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["create"], {}) == 2
    assert ADMIN_URL in capsys.readouterr().err


# --- the tests' own server, on an existing one --------------------------------------


@pytest.fixture
def native(admin_url: str) -> PostgresServer:
    """A test server that uses the session's server as its "existing" one."""
    return PostgresServer(environ={NATIVE_URL: admin_url}, process_id=4242)


def test_a_named_server_gets_databases_with_the_runs_own_names(
    native: PostgresServer, admin_url: str
) -> None:
    first = native.database()
    second = native.database(migrated=False)
    try:
        assert first.rsplit("/", 1)[1] == "bg_test_4242_1"
        assert second.rsplit("/", 1)[1] == "bg_test_4242_2"
        assert {
            "bg_test_4242_template",
            "bg_test_4242_1",
            "bg_test_4242_2",
        } <= databases(admin_url)
        with psycopg.connect(first) as connection:
            assert connection.execute(
                "SELECT version_num FROM alembic_version"
            ).fetchone()
        with psycopg.connect(second) as connection:
            assert connection.execute(
                "SELECT to_regclass('alembic_version')"
            ).fetchone() == (None,)
    finally:
        native.stop()


def test_a_dropped_database_is_gone_and_the_others_stay(
    native: PostgresServer, admin_url: str
) -> None:
    first, second = native.database(), native.database()
    try:
        native.drop(first)

        found = databases(admin_url)
        assert "bg_test_4242_1" not in found
        assert "bg_test_4242_2" in found
    finally:
        native.drop(second)
        native.stop()


def test_stopping_drops_the_template_and_what_was_left_but_nothing_else(
    native: PostgresServer, admin_url: str
) -> None:
    before = databases(admin_url)
    native.database()
    native.database(migrated=False)

    native.stop()

    assert databases(admin_url) == before


def test_a_second_run_on_the_server_uses_other_names(
    native: PostgresServer, admin_url: str
) -> None:
    other = PostgresServer(environ={NATIVE_URL: admin_url}, process_id=4243)
    try:
        native.database()
        other.database()

        assert {"bg_test_4242_template", "bg_test_4243_template"} <= databases(
            admin_url
        )
    finally:
        other.stop()
        native.stop()


def test_a_named_server_never_starts_the_container() -> None:
    def never() -> None:
        raise AssertionError("the container started")

    server = PostgresServer(
        start=never,  # type: ignore[arg-type]
        environ={NATIVE_URL: POSTGRES.maintenance_url()},
        process_id=4244,
    )
    try:
        server.database()
    finally:
        server.stop()


@pytest.mark.parametrize("ci", ["", "true"])
def test_a_named_server_that_is_not_there_fails_the_test_and_never_skips(
    ci: str,
) -> None:
    server = PostgresServer(environ={NATIVE_URL: NOBODY_HOME, "CI": ci})

    for _ in range(2):
        with pytest.raises(pytest.fail.Exception) as raised:
            server.database()
        message = str(raised.value)
        assert NATIVE_URL in message
        assert CANARY not in message
        assert "127.0.0.1:1" in message


def test_an_unreadable_name_fails_the_test_without_echoing_it() -> None:
    server = PostgresServer(environ={NATIVE_URL: f"not a url {CANARY}"})

    with pytest.raises(pytest.fail.Exception) as raised:
        server.database()

    assert CANARY not in str(raised.value)


def test_stopping_a_named_server_that_never_started_does_nothing() -> None:
    PostgresServer(environ={NATIVE_URL: NOBODY_HOME}).stop()
