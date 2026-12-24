"""The bot token values: what they show, and how a revocation or a use changes them
(spec BG-49, F001, U001)."""

from dataclasses import replace
from datetime import timedelta

from server_builders import NOW

from backgammon_server.application.bot_tokens import (
    BotToken,
    IssuedToken,
    NewToken,
)
from backgammon_server.application.ids import BotTokenId, TokenHash, UserId

SHOWN = "bgb_SHOWNSHOWNSHOWNSHOWNSHOWNSHOWNSHOWN"
DIGEST = TokenHash("d" * 64)


def a_token() -> BotToken:
    return BotToken(
        id=BotTokenId("t-1"),
        bot_id=UserId("bot-1"),
        label="laptop",
        prefix="bgb_SHOWNSE",
        token_hash=DIGEST,
        created_at=NOW,
    )


def test_a_new_token_is_live_and_unused() -> None:
    token = a_token()

    assert token.last_used_at is None
    assert token.revoked_at is None
    assert not token.is_revoked


def test_no_repr_shows_a_secret_or_a_hash() -> None:
    token = a_token()
    new = NewToken(secret=SHOWN, prefix=token.prefix, token_hash=DIGEST)
    issued = IssuedToken(token=token, secret=SHOWN)

    for shown in (repr(token), repr(new), repr(issued), str(issued)):
        assert SHOWN not in shown
        assert DIGEST not in shown
    assert token.prefix in repr(token)


def test_a_revocation_is_the_first_one() -> None:
    revoked = a_token().with_revocation(NOW)

    assert revoked.is_revoked
    assert revoked.revoked_at == NOW
    assert revoked.with_revocation(NOW + timedelta(hours=1)).revoked_at == NOW


def test_a_use_is_the_latest_one() -> None:
    used = a_token().with_use(NOW)

    assert used.last_used_at == NOW
    assert used.with_use(NOW + timedelta(minutes=5)).last_used_at == NOW + timedelta(
        minutes=5
    )
    assert used.with_use(NOW - timedelta(minutes=5)).last_used_at == NOW


def test_a_use_and_a_revocation_change_one_field_each() -> None:
    token = a_token()

    assert token.with_use(NOW) == replace(token, last_used_at=NOW)
    assert token.with_revocation(NOW) == replace(token, revoked_at=NOW)
