"""Shared pytest configuration for the MCP server's tests.

The Hypothesis profiles, and the PostgreSQL of the acceptance tests (BG-62).

``backend/conftest.py`` registers the profiles for the backend's tests; pytest loads it
for nothing under ``sdk/``, so this file registers the same three, with the same sizes,
and ``HYPOTHESIS_PROFILE`` picks one in the same way: ``dev`` (the default, 100
examples), ``ci`` (2,000) and ``nightly`` (100,000). In a run of the whole workspace the
backend's file has loaded its profile already, and loading it again here changes
nothing.

The acceptance tests run the real server over PostgreSQL. They use the server's own
helper (``server_postgres``): a container for the session, started when a test first
asks for a database, and a fresh database for each test. Without Docker a local run
skips them, with the reason; with ``CI`` set they fail, so CI never stops running them
unnoticed. The fixture below stops the container when the tests end.
"""

import os
from collections.abc import Iterator
from typing import Final

import pytest
from hypothesis import settings
from server_postgres import POSTGRES

DEFAULT_PROFILE: Final = "dev"

settings.register_profile(DEFAULT_PROFILE, max_examples=100)
settings.register_profile("ci", max_examples=2_000, deadline=None, print_blob=True)
settings.register_profile(
    "nightly", max_examples=100_000, deadline=None, print_blob=True
)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE") or DEFAULT_PROFILE)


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
