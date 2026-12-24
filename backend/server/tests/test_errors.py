"""The application's errors: one hierarchy, grouped as the delivery layer maps it."""

from datetime import timedelta

import pytest

from backgammon_server.application.errors import (
    ApplicationError,
    AuthenticationError,
    BotNotFoundError,
    ConflictError,
    DuplicateCommandError,
    DuplicateIdError,
    LimitReachedError,
    MatchNotFoundError,
    MatchSessionClosedError,
    NotAParticipantError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitedError,
    RoleRequiredError,
    SessionExpiredError,
    SessionNotFoundError,
    StaleTurnError,
    TooManyMatchesError,
    UserNotFoundError,
    VersionConflictError,
)
from backgammon_server.application.ids import TurnId


@pytest.mark.parametrize(
    ("error", "group"),
    [
        (SessionNotFoundError, AuthenticationError),
        (SessionExpiredError, AuthenticationError),
        (RoleRequiredError, PermissionDeniedError),
        (NotAParticipantError, PermissionDeniedError),
        (MatchNotFoundError, NotFoundError),
        (BotNotFoundError, NotFoundError),
        (UserNotFoundError, NotFoundError),
        (VersionConflictError, ConflictError),
        (DuplicateCommandError, ConflictError),
        (DuplicateIdError, ConflictError),
    ],
)
def test_each_error_belongs_to_one_group_of_the_hierarchy(
    error: type[ApplicationError], group: type[ApplicationError]
) -> None:
    groups = {
        AuthenticationError,
        PermissionDeniedError,
        NotFoundError,
        ConflictError,
    }

    assert issubclass(error, group)
    assert not any(issubclass(error, other) for other in groups - {group})


@pytest.mark.parametrize(
    "group",
    [
        AuthenticationError,
        PermissionDeniedError,
        NotFoundError,
        ConflictError,
        StaleTurnError,
    ],
)
def test_every_group_is_an_application_error(group: type[ApplicationError]) -> None:
    assert issubclass(group, ApplicationError)
    assert issubclass(ApplicationError, Exception)


def test_a_stale_turn_carries_both_turn_ids_and_names_them() -> None:
    error = StaleTurnError(current=TurnId(12), received=TurnId(9))

    assert (error.current, error.received) == (12, 9)
    assert str(error) == (
        "the command acts on turn 9, but the match is at turn 12: "
        "it was meant for a decision that has already been taken"
    )


def test_a_stopped_match_session_has_an_error_of_its_own() -> None:
    groups = (
        AuthenticationError,
        PermissionDeniedError,
        NotFoundError,
        ConflictError,
        StaleTurnError,
    )

    assert issubclass(MatchSessionClosedError, ApplicationError)
    assert not issubclass(MatchSessionClosedError, groups)


@pytest.mark.parametrize("error", [RateLimitedError, TooManyMatchesError])
def test_each_abuse_limit_is_a_limit_reached_error_of_its_own(
    error: type[ApplicationError],
) -> None:
    groups = (
        AuthenticationError,
        PermissionDeniedError,
        NotFoundError,
        ConflictError,
        StaleTurnError,
    )

    assert issubclass(error, LimitReachedError)
    assert issubclass(LimitReachedError, ApplicationError)
    assert not issubclass(error, groups)


def test_a_rate_limited_call_says_how_long_to_wait() -> None:
    error = RateLimitedError("too many calls", retry_after=timedelta(seconds=3))

    assert (error.retry_after, str(error)) == (timedelta(seconds=3), "too many calls")


@pytest.mark.parametrize("wait", [timedelta(0), timedelta(seconds=-1)])
def test_a_rate_limited_call_waits_a_positive_time(wait: timedelta) -> None:
    with pytest.raises(ValueError, match="positive"):
        RateLimitedError("too many calls", retry_after=wait)
