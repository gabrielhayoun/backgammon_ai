"""The Claude agent's errors: one branch of the AI package's hierarchy."""

import pytest

from backgammon_ai.errors import AiError
from backgammon_ai.llm.errors import (
    InvalidReplyError,
    LlmCallError,
    LlmError,
    LlmTimeoutError,
)


@pytest.mark.parametrize("error", [LlmCallError, LlmTimeoutError, InvalidReplyError])
def test_every_error_is_a_claude_error_and_an_ai_error(
    error: type[LlmError],
) -> None:
    assert issubclass(error, LlmError)
    assert issubclass(error, AiError)


def test_a_timeout_is_a_failed_call() -> None:
    assert issubclass(LlmTimeoutError, LlmCallError)


def test_an_invalid_reply_is_a_value_error_like_the_packages_invalid_values() -> None:
    assert issubclass(InvalidReplyError, ValueError)
    assert not issubclass(LlmCallError, ValueError)
