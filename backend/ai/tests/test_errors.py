"""The AI package's error hierarchy."""

import pytest

from backgammon_ai.errors import (
    AiError,
    DeadlineExceededError,
    InvalidConfigurationError,
    InvalidDecisionError,
    InvalidRequestError,
    NotationError,
    PolicyFailedError,
    PolicyPoolError,
    PoolClosedError,
    WorkerLostError,
)
from backgammon_engine import EngineError

INVALID_VALUES = [
    InvalidRequestError,
    InvalidDecisionError,
    InvalidConfigurationError,
    NotationError,
]
POOL_FAILURES = [
    DeadlineExceededError,
    WorkerLostError,
    PolicyFailedError,
    PoolClosedError,
]


@pytest.mark.parametrize("error", [*INVALID_VALUES, PolicyPoolError, *POOL_FAILURES])
def test_every_error_is_an_ai_error(error: type[Exception]) -> None:
    assert issubclass(error, AiError)


@pytest.mark.parametrize("error", INVALID_VALUES)
def test_invalid_requests_decisions_settings_and_notation_are_value_errors(
    error: type[Exception],
) -> None:
    assert issubclass(error, ValueError)


@pytest.mark.parametrize("error", POOL_FAILURES)
def test_pool_failures_share_one_base_and_are_not_value_errors(
    error: type[Exception],
) -> None:
    assert issubclass(error, PolicyPoolError)
    assert not issubclass(error, ValueError)


def test_the_hierarchy_does_not_reuse_the_engines_errors() -> None:
    assert not issubclass(AiError, EngineError)
