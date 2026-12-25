"""The SDK's errors: one hierarchy, each with what a caller acts on (BG-51, F001)."""

import pytest

from backgammon_bot.errors import (
    BotSdkError,
    CommandRefusedError,
    ConnectionLostError,
    InvalidChoiceError,
    InvalidServerUrlError,
    ProtocolViolationError,
    TokenRejectedError,
    TooManyCallsError,
    UnsupportedVersionError,
)


@pytest.mark.parametrize(
    "error",
    [
        InvalidServerUrlError("a url"),
        ConnectionLostError("a loss"),
        TooManyCallsError("a limit"),
        TokenRejectedError("a token"),
        UnsupportedVersionError("a version"),
        ProtocolViolationError("a violation"),
        InvalidChoiceError("a choice"),
        CommandRefusedError("STALE_TURN", "a refusal"),
    ],
)
def test_every_error_is_a_bot_sdk_error(error: BotSdkError) -> None:
    assert isinstance(error, BotSdkError)
    assert str(error)


def test_an_invalid_url_is_also_a_value_error() -> None:
    assert isinstance(InvalidServerUrlError("nope"), ValueError)


def test_a_rate_limit_says_how_long_to_wait_when_the_server_did() -> None:
    assert TooManyCallsError("limit", retry_after=7).retry_after == 7
    assert TooManyCallsError("limit").retry_after is None


def test_a_refusal_carries_its_code_and_words() -> None:
    refused = CommandRefusedError("WRONG_PHASE", "the match is not waiting for a roll")

    assert refused.code == "WRONG_PHASE"
    assert refused.message == "the match is not waiting for a roll"
    assert str(refused) == "WRONG_PHASE: the match is not waiting for a roll"
