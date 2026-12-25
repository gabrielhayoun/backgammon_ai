"""The PostgreSQL store: the adapters behind the application's storage ports (ADR-009).

:class:`PostgresDatabase` is the entry point: built from ``BG_DATABASE_URL``, its
:meth:`~PostgresDatabase.unit_of_work` opens units of work over the match, user and
session repositories, exactly as the in-memory store's does, and the same repository
contract suite checks both. The modules:

- :mod:`~backgammon_server.infrastructure.postgres.database`: the URL and the engine;
- :mod:`~backgammon_server.infrastructure.postgres.unit_of_work`, ``repositories`` and
  ``stage``: the units of work, which stage their writes until the commit;
- :mod:`~backgammon_server.infrastructure.postgres.tables` and ``rows``: the schema, and
  the application's values as rows;
- :mod:`~backgammon_server.infrastructure.postgres.codec` and ``readers``: events and
  snapshots as versioned JSON, and checked reads of stored values;
- :mod:`~backgammon_server.infrastructure.postgres.errors`: the database's errors as the
  ports' errors;
- :mod:`~backgammon_server.infrastructure.postgres.migrate`: the ``backgammon-db``
  command, over the Alembic migrations in ``migrations/``.
"""

from backgammon_server.infrastructure.postgres.database import (
    InvalidDatabaseUrlError,
    PostgresDatabase,
    postgres_url,
)
from backgammon_server.infrastructure.postgres.errors import StorageError
from backgammon_server.infrastructure.postgres.operator_stores import (
    PostgresLlmUsageStore,
    PostgresOperatorSettingsStore,
)
from backgammon_server.infrastructure.postgres.readers import CodecError
from backgammon_server.infrastructure.postgres.repositories import (
    PostgresBotTokenRepository,
    PostgresMatchRepository,
    PostgresSessionRepository,
    PostgresUserRepository,
)
from backgammon_server.infrastructure.postgres.unit_of_work import PostgresUnitOfWork

__all__ = [
    "CodecError",
    "InvalidDatabaseUrlError",
    "PostgresBotTokenRepository",
    "PostgresDatabase",
    "PostgresLlmUsageStore",
    "PostgresMatchRepository",
    "PostgresOperatorSettingsStore",
    "PostgresSessionRepository",
    "PostgresUnitOfWork",
    "PostgresUserRepository",
    "StorageError",
    "postgres_url",
]
