"""The arena's errors: one branch of the AI package's hierarchy."""

import pytest

from backgammon_ai.arena.errors import (
    ArenaError,
    EndlessGameError,
    InvalidSampleError,
    PlayerQuitError,
    UnknownBotError,
)
from backgammon_ai.errors import AiError

ARENA_ERRORS = [UnknownBotError, EndlessGameError, PlayerQuitError, InvalidSampleError]


@pytest.mark.parametrize("error", ARENA_ERRORS)
def test_every_arena_error_is_an_arena_error_and_an_ai_error(
    error: type[Exception],
) -> None:
    assert issubclass(error, ArenaError)
    assert issubclass(error, AiError)


def test_an_unknown_bot_is_a_failed_lookup() -> None:
    assert issubclass(UnknownBotError, LookupError)


def test_a_sample_too_small_or_out_of_range_is_an_invalid_value() -> None:
    assert issubclass(InvalidSampleError, ValueError)


@pytest.mark.parametrize("error", [EndlessGameError, PlayerQuitError])
def test_games_that_stop_are_neither_lookups_nor_invalid_values(
    error: type[Exception],
) -> None:
    assert not issubclass(error, LookupError | ValueError)
