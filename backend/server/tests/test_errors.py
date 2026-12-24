"""The application's errors: one hierarchy, grouped as the delivery layer maps it."""

import pytest

from backgammon_server.application.errors import (
    ApplicationError,
    AuthenticationError,
    BotNotFoundError,
    ConflictError,
    DuplicateCommandError,
    DuplicateIdError,
    MatchNotFoundError,
    MatchSessionClosedError,
    NotAParticipantError,
    NotFoundError,
    PermissionDeniedError,
    RoleRequiredError,
    SessionExpiredError,
    SessionNotFoundError,
    StaleTurnError,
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
