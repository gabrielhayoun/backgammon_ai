"""The migrations and ``backgammon-db`` (spec BG-35, U012, U013, I002, I003, I009).

The first tests need no database: Alembic writes the migrations' SQL instead of running
it (``--sql``), and the command refuses what it cannot run. The others migrate real
PostgreSQL databases (see ``server_postgres``).
"""

import shutil
from importlib.metadata import entry_points
from importlib.resources import as_file, files
from pathlib import Path
from typing import Final

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect
from sqlalchemy.pool import NullPool

from backgammon_server.infrastructure.postgres.database import postgres_url
from backgammon_server.infrastructure.postgres.migrate import (
    SCRIPT_LOCATION,
    alembic_config,
    main,
)
from backgammon_server.infrastructure.postgres.tables import metadata

TABLES: Final = ("users", "sessions", "matches", "match_events", "match_commands")
"""The tables of the baseline revision, in the order it creates them."""

HIDDEN: Final = "s3cret-pw"
"""A password that no message may show."""


def table_names(url: str) -> set[str]:
    """Return the names of the tables of the database at ``url``."""
    engine = create_engine(postgres_url(url), poolclass=NullPool)
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def revision_of(url: str) -> str | None:
    """Return the revision the database at ``url`` is at, if any."""
    engine = create_engine(postgres_url(url), poolclass=NullPool)
    try:
        with engine.connect() as connection:
            return MigrationContext.configure(connection).get_current_revision()
    finally:
        engine.dispose()


# ------------------------------------------------------------- without a database


def test_the_baselines_sql_is_written_without_a_database(
    capsys: pytest.CaptureFixture[str],
) -> None:
    main(["upgrade", "head", "--sql"], environ={})

    sql = capsys.readouterr().out
    for table in TABLES:
        assert f"CREATE TABLE {table} (" in sql
    assert "CONSTRAINT pk_match_events PRIMARY KEY (match_id, seq)" in sql
    assert "CONSTRAINT pk_match_commands PRIMARY KEY (match_id, cmd_id)" in sql
    assert "INSERT INTO alembic_version (version_num) VALUES ('0001')" in sql


def test_the_baselines_downgrade_drops_its_tables(
    capsys: pytest.CaptureFixture[str],
) -> None:
    main(["downgrade", "0001:base", "--sql"], environ={})

    sql = capsys.readouterr().out
    for table in TABLES:
        assert f"DROP TABLE {table};" in sql
    assert (
        "DELETE FROM alembic_version WHERE alembic_version.version_num = '0001'" in sql
    )


def test_migrating_without_a_database_url_is_refused_naming_the_variable(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as raised:
        main(["upgrade", "head"], environ={})

    assert raised.value.code not in {0, None}
    printed = capsys.readouterr()
    assert "BG_DATABASE_URL is not set" in printed.out + printed.err


def test_an_invalid_database_url_is_refused_without_being_echoed() -> None:
    environ = {"BG_DATABASE_URL": f"mysql://backgammon:{HIDDEN}@db.example/games"}

    with pytest.raises(SystemExit) as raised:
        main(["upgrade", "head"], environ=environ)

    message = str(raised.value.code)
    assert message.startswith("backgammon-db: the database URL names 'mysql'")
    assert HIDDEN not in message


def test_a_command_is_needed(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as raised:
        main([], environ={})

    assert raised.value.code == 2
    assert "a command is needed" in capsys.readouterr().err


def test_the_configuration_points_at_the_packages_migrations() -> None:
    config = alembic_config()

    assert config.get_main_option("script_location") == SCRIPT_LOCATION
    assert config.attributes == {}


def test_the_command_is_installed_as_backgammon_db() -> None:
    (script,) = entry_points(group="console_scripts", name="backgammon-db")

    assert script.value == "backgammon_server.infrastructure.postgres.migrate:main"


def test_the_migrations_ship_inside_the_package() -> None:
    migrations = files("backgammon_server.infrastructure.postgres") / "migrations"

    assert (migrations / "env.py").is_file()
    assert (migrations / "script.py.mako").is_file()
    assert (migrations / "versions" / "0001_baseline.py").is_file()


def test_a_revision_from_the_template_follows_the_baseline(tmp_path: Path) -> None:
    scripts = tmp_path / "migrations"
    with as_file(files("backgammon_server.infrastructure.postgres")) as package:
        shutil.copytree(
            package / "migrations",
            scripts,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
    config = Config()
    config.set_main_option("script_location", str(scripts))

    command.revision(config, message="add the history", rev_id="0002")

    revision = ScriptDirectory.from_config(config).get_revision("0002")
    assert revision is not None
    assert revision.down_revision == "0001"
    source = (scripts / "versions" / "0002_add_the_history.py").read_text()
    compile(source, "0002_add_the_history.py", "exec")
    assert "revision: str = '0002'" in source
    assert "down_revision: str | None = '0001'" in source


# ---------------------------------------------------------------- with a database


def test_upgrading_an_empty_database_creates_the_tables(
    empty_database_url: str,
) -> None:
    config = alembic_config(postgres_url(empty_database_url))

    command.upgrade(config, "head")

    assert table_names(empty_database_url) == {*TABLES, "alembic_version"}
    assert revision_of(empty_database_url) == "0001"


def test_downgrading_to_base_drops_them_and_upgrading_again_works(
    empty_database_url: str,
) -> None:
    config = alembic_config(postgres_url(empty_database_url))
    command.upgrade(config, "head")

    command.downgrade(config, "base")

    assert table_names(empty_database_url) == {"alembic_version"}
    assert revision_of(empty_database_url) is None

    command.upgrade(config, "head")

    assert table_names(empty_database_url) == {*TABLES, "alembic_version"}


def test_the_migrated_schema_is_the_one_the_tables_describe(database_url: str) -> None:
    engine = create_engine(postgres_url(database_url), poolclass=NullPool)
    try:
        with engine.connect() as connection:
            differences = compare_metadata(
                MigrationContext.configure(connection), metadata
            )
    finally:
        engine.dispose()

    assert differences == []


def test_backgammon_db_migrates_the_database_of_bg_database_url(
    empty_database_url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    environ = {"BG_DATABASE_URL": empty_database_url}

    main(["upgrade", "head"], environ=environ)
    main(["current"], environ=environ)

    assert "0001 (head)" in capsys.readouterr().out
    assert table_names(empty_database_url) == {*TABLES, "alembic_version"}
