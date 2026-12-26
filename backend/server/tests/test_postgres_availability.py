"""Without PostgreSQL, a local run skips the tests; CI fails them (BG-35, U014, BG-85).

The rule lives in ``server_postgres``: when the container cannot start, a test that
needs PostgreSQL is skipped with the reason and the two ways to run it (a server that
``BG_TEST_DATABASE_URL`` names, or Docker), unless the ``CI`` variable is set, as GitHub
Actions sets it; then the test fails, so CI never stops testing PostgreSQL unnoticed.
"""

import pytest
from server_postgres import POSTGRES_IMAGE, PostgresServer, in_ci, unavailable
from testcontainers.community.postgres import PostgresContainer

REASON = "DockerException: Error while fetching server API version"


class BrokenDocker:
    """Fails to start a container, and counts the attempts."""

    def __init__(self) -> None:
        self.attempts = 0

    def __call__(self) -> PostgresContainer:
        self.attempts += 1
        raise RuntimeError(REASON)


@pytest.mark.parametrize("value", [None, "", "0", "false", "False", "no", "off"])
def test_outside_ci_a_missing_postgresql_skips_the_test_saying_why(
    value: str | None,
) -> None:
    environ = {} if value is None else {"CI": value}

    assert not in_ci(environ)
    with pytest.raises(pytest.skip.Exception) as raised:
        unavailable(REASON, environ)

    message = str(raised.value)
    assert REASON in message
    assert "BG_TEST_DATABASE_URL" in message
    assert "make db-local-up" in message
    assert "start Docker" in message


@pytest.mark.parametrize("value", ["true", "TRUE", "1", "yes"])
def test_in_ci_a_missing_postgresql_fails_the_test(value: str) -> None:
    environ = {"CI": value}

    assert in_ci(environ)
    with pytest.raises(pytest.fail.Exception) as raised:
        unavailable(REASON, environ)

    message = str(raised.value)
    assert REASON in message
    assert "CI is set" in message


def test_a_failed_start_is_remembered_so_later_tests_skip_at_once() -> None:
    docker = BrokenDocker()
    server = PostgresServer(start=docker, environ={})

    for migrated in (True, False):
        with pytest.raises(pytest.skip.Exception, match=f"RuntimeError: {REASON}"):
            server.database(migrated=migrated)

    assert docker.attempts == 1


def test_in_ci_a_failed_start_fails_the_test() -> None:
    server = PostgresServer(start=BrokenDocker(), environ={"CI": "true"})

    with pytest.raises(pytest.fail.Exception, match="CI is set"):
        server.database()


def test_stopping_a_server_that_never_started_does_nothing() -> None:
    docker = BrokenDocker()

    PostgresServer(start=docker, environ={}).stop()

    assert docker.attempts == 0


def test_the_image_is_pinned_to_an_exact_release() -> None:
    assert POSTGRES_IMAGE == "postgres:17.11"
