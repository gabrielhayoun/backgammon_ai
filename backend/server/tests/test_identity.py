"""Users, sessions and principals: who acts on the platform, and with which rights."""

from datetime import UTC, datetime, timedelta

import pytest

from backgammon_server.application.identity import (
    Principal,
    Role,
    Session,
    User,
    UserKind,
)
from backgammon_server.application.ids import SessionId, UserId

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
DAY = timedelta(days=1)


def a_user(
    kind: UserKind = UserKind.GUEST, roles: frozenset[Role] = frozenset({Role.PLAYER})
) -> User:
    return User(
        id=UserId("user-1"),
        kind=kind,
        display_name="Guest 7F3A",
        roles=roles,
        created_at=NOW,
    )


def a_session(expires_at: datetime) -> Session:
    return Session(
        id=SessionId("session-1"),
        user_id=UserId("user-1"),
        created_at=NOW,
        expires_at=expires_at,
    )


def test_a_principal_is_its_users_identity_kind_roles_and_name() -> None:
    user = a_user(UserKind.REGISTERED, frozenset({Role.PLAYER, Role.ADMIN}))

    principal = Principal.of(user)

    assert principal == Principal(
        user_id=UserId("user-1"),
        kind=UserKind.REGISTERED,
        roles=frozenset({Role.PLAYER, Role.ADMIN}),
        display_name="Guest 7F3A",
    )


@pytest.mark.parametrize(
    ("kind", "human"),
    [(UserKind.GUEST, True), (UserKind.REGISTERED, True), (UserKind.BOT, False)],
)
def test_every_principal_but_a_bot_is_human(kind: UserKind, human: bool) -> None:
    assert Principal.of(a_user(kind)).is_human is human


@pytest.mark.parametrize("role", list(Role))
def test_a_principal_has_exactly_the_roles_of_its_user(role: Role) -> None:
    principal = Principal.of(a_user(roles=frozenset({role})))

    assert principal.has_role(role)
    assert not any(principal.has_role(other) for other in Role if other is not role)


def test_people_and_built_in_bots_have_no_owner_and_other_bots_have_one() -> None:
    owned = User(
        id=UserId("bot-7"),
        kind=UserKind.BOT,
        display_name="Gnu",
        roles=frozenset({Role.PLAYER}),
        created_at=NOW,
        owner_id=UserId("user-1"),
    )

    assert a_user().owner_id is None
    assert owned.owner_id == "user-1"


def test_a_session_is_valid_until_its_expiry_and_expired_from_then_on() -> None:
    session = a_session(expires_at=NOW + DAY)

    assert not session.is_expired(NOW)
    assert not session.is_expired(NOW + DAY - timedelta(seconds=1))
    assert session.is_expired(NOW + DAY)
    assert session.is_expired(NOW + 2 * DAY)


@pytest.mark.parametrize("expires_at", [NOW, NOW - timedelta(seconds=1)])
def test_a_session_must_expire_after_it_starts(expires_at: datetime) -> None:
    with pytest.raises(ValueError, match="expires after it is created"):
        a_session(expires_at)


@pytest.mark.parametrize(
    ("enum", "values"),
    [
        (UserKind, ["guest", "registered", "bot"]),
        (Role, ["player", "bot_owner", "admin"]),
    ],
)
def test_kinds_and_roles_have_stable_lower_case_values(
    enum: type[UserKind] | type[Role], values: list[str]
) -> None:
    assert [member.value for member in enum] == values
