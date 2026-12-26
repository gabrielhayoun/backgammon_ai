"""Fixtures shared by the server's tests: the PostgreSQL server and its databases.

The container starts only when a test first asks for a database (``server_postgres``),
and the session fixture below stops it when the tests end.
"""

import logging
from collections.abc import Iterator

import pytest
from server_postgres import POSTGRES

_CONFIGURED_LOGGERS = (
    "",
    "uvicorn",
    "uvicorn.error",
    "uvicorn.access",
    "httpx",
    "httpx2",
    "httpcore",
    "anthropic",
    "openai",
    "websockets",
)
"""The loggers that ``configure_logging`` changes: a test that calls it leaves them
as it found them."""


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    """Give every test the logging it found, whatever it configured (BG-73)."""
    saved = {
        name: (
            logger.handlers[:],
            logger.level,
            logger.propagate,
            logger.disabled,
        )
        for name in _CONFIGURED_LOGGERS
        for logger in (logging.getLogger(name),)
    }
    yield
    for name, (handlers, level, propagate, disabled) in saved.items():
        logger = logging.getLogger(name)
        logger.handlers[:] = handlers
        logger.setLevel(level)
        logger.propagate = propagate
        logger.disabled = disabled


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
