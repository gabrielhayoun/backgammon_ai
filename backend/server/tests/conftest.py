"""Fixtures shared by the server's tests: the PostgreSQL server and its databases.

The container starts only when a test first asks for a database (``server_postgres``),
and the session fixture below stops it when the tests end.
"""

from collections.abc import Iterator

import pytest
from server_postgres import POSTGRES


@pytest.fixture(scope="session", autouse=True)
def postgres_server() -> Iterator[None]:
    """Stop the session's PostgreSQL container, if a test started it."""
    yield
    POSTGRES.stop()


@pytest.fixture
def database_url() -> Iterator[str]:
    """Give a fresh database at the latest revision; drop it after the test."""
    url = POSTGRES.database()
    yield url
    POSTGRES.drop(url)


@pytest.fixture
def empty_database_url() -> Iterator[str]:
    """Give a fresh database without any table; drop it after the test."""
    url = POSTGRES.database(migrated=False)
    yield url
    POSTGRES.drop(url)
