"""Alembic's environment: how the server's migrations reach PostgreSQL (ADR-009).

Alembic runs this file for each command that reaches the database, and for those that
write the migrations' SQL instead (``--sql``), which need no database. The configuration
comes from :func:`backgammon_server.infrastructure.postgres.migrate.alembic_config`,
which carries the database's URL. Only Alembic may run this file: pytest's doctest
collection, which imports every module, leaves it out.

The migrations run in one transaction, through psycopg's synchronous driver, the same
driver the store uses asynchronously.
"""

from alembic import context
from alembic.util import CommandError
from sqlalchemy import URL, create_engine, pool

from backgammon_server.infrastructure.postgres.migrate import DATABASE_URL
from backgammon_server.infrastructure.postgres.tables import metadata


def run_migrations_offline() -> None:
    """Write the migrations' SQL to the output, without a database."""
    context.configure(
        dialect_name="postgresql", target_metadata=metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run the migrations against the configured database, in one transaction.

    :raises CommandError: If no database is configured: ``BG_DATABASE_URL`` is unset.
    """
    url = context.config.attributes.get(DATABASE_URL)
    if not isinstance(url, URL):
        msg = (
            "BG_DATABASE_URL is not set: set it to the PostgreSQL database to migrate, "
            "such as the one make db-up prints"
        )
        raise CommandError(msg)
    engine = create_engine(url, poolclass=pool.NullPool)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
