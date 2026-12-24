"""The Claude agent's errors: one branch of the AI package's hierarchy."""

import pytest

from backgammon_ai.errors import AiError
from backgammon_ai.llm.errors import (
    ClaudeCallError,
    ClaudeError,
    ClaudeTimeoutError,
    InvalidReplyError,
)


@pytest.mark.parametrize(
    "error", [ClaudeCallError, ClaudeTimeoutError, InvalidReplyError]
)
def test_every_error_is_a_claude_error_and_an_ai_error(
    error: type[ClaudeError],
) -> None:
    assert issubclass(error, ClaudeError)
    assert issubclass(error, AiError)


def test_a_timeout_is_a_failed_call() -> None:
    assert issubclass(ClaudeTimeoutError, ClaudeCallError)


def test_an_invalid_reply_is_a_value_error_like_the_packages_invalid_values() -> None:
    assert issubclass(InvalidReplyError, ValueError)
    assert not issubclass(ClaudeCallError, ValueError)
