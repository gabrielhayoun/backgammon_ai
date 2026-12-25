"""Verifying a presented bot token: the principal, and every refusal (spec BG-49, F007,
S003, U006); and the token's id, which keys the Bot API's limits (spec BG-50, Q004)."""

from datetime import datetime, timedelta

import pytest
from server_bots import BotRig
from server_builders import ALICE, NOW, run_async
from server_fakes import WrappedUnitOfWork

from backgammon_server.application.bot_tokens import (
    AuthenticatedBot,
    BotToken,
    IssuedToken,
)
from backgammon_server.application.errors import (
    AuthenticationError,
    InvalidBotTokenError,
    RevokedBotTokenError,
)
from backgammon_server.application.identity import Principal, Role, User, UserKind
from backgammon_server.application.ids import BotTokenId, TokenHash, UserId
from backgammon_server.application.ports import (
    BotTokenRepository,
    UnitOfWork,
    UnitOfWorkFactory,
)
from backgammon_server.application.verify_bot_token import VerifyBotToken
from backgammon_server.infrastructure.tokens import RandomTokenSource


async def issued_token(rig: BotRig) -> tuple[User, IssuedToken]:
    """Register a bot and issue it a token."""
    bot = await rig.register_bot.execute("Sparring Partner")
    return bot, await rig.issue_bot_token.execute(bot.id, label="laptop")


def never_opened() -> UnitOfWork:
    """Stand in for a store that a malformed token must never reach."""
    msg = "the store was opened"
    raise AssertionError(msg)


async def stored(rig: BotRig, issued: IssuedToken) -> BotToken:
    """Read the token back from the store."""
    async with rig.unit_of_work() as uow:
        token = await uow.bot_tokens.by_prefix(issued.token.prefix)
    assert token is not None
    return token


@run_async
async def test_a_live_token_gives_the_principal_of_its_bot() -> None:
    rig = BotRig()
    bot, issued = await issued_token(rig)

    caller = await rig.verify_bot_token.execute(issued.secret)

    principal = caller.principal
    assert principal == Principal.of(bot)
    assert principal.kind is UserKind.BOT
    assert principal.has_role(Role.PLAYER)
    assert not principal.is_human


@run_async
async def test_a_live_token_names_itself_by_its_id_never_by_its_secret() -> None:
    rig = BotRig()
    _, issued = await issued_token(rig)

    caller = await rig.verify_bot_token.execute(issued.secret)

    assert caller == AuthenticatedBot(
        principal=caller.principal, token_id=issued.token.id
    )
    assert issued.secret not in repr(caller)


@run_async
async def test_tokens_of_two_bots_give_each_its_own_principal() -> None:
    rig = BotRig()
    first, first_token = await issued_token(rig)
    second, second_token = await issued_token(rig)

    first_caller = await rig.verify_bot_token.execute(first_token.secret)
    second_caller = await rig.verify_bot_token.execute(second_token.secret)

    assert first_caller.principal.user_id == first.id
    assert second_caller.principal.user_id == second.id
    assert first_caller.token_id != second_caller.token_id


@run_async
async def test_a_use_is_recorded_at_most_once_a_minute() -> None:
    rig = BotRig()
    _, issued = await issued_token(rig)
    assert (await stored(rig, issued)).last_used_at is None

    await rig.verify_bot_token.execute(issued.secret)
    assert (await stored(rig, issued)).last_used_at == NOW

    rig.clock.advance(timedelta(seconds=59))
    await rig.verify_bot_token.execute(issued.secret)
    assert (await stored(rig, issued)).last_used_at == NOW

    rig.clock.advance(timedelta(seconds=1))
    await rig.verify_bot_token.execute(issued.secret)
    assert (await stored(rig, issued)).last_used_at == NOW + timedelta(seconds=60)


@pytest.mark.parametrize(
    "presented",
    ["", "bgb_", "not a token", "Bearer x", "bgb_" + "é" * 43, "bgb_" + "A" * 10_000],
    ids=lambda presented: f"{presented[:10]!r}",
)
@run_async
async def test_a_text_that_is_not_shaped_like_a_token_never_reaches_the_store(
    presented: str,
) -> None:
    verify = VerifyBotToken(
        unit_of_work=never_opened, clock=BotRig().clock, tokens=RandomTokenSource()
    )

    with pytest.raises(InvalidBotTokenError):
        await verify.execute(presented)


@run_async
async def test_a_well_formed_token_that_was_never_issued_is_refused() -> None:
    rig = BotRig()
    await issued_token(rig)
    stranger = RandomTokenSource().new_token().secret

    with pytest.raises(InvalidBotTokenError) as refused:
        await rig.verify_bot_token.execute(stranger)

    assert stranger not in str(refused.value)


@run_async
async def test_a_revoked_token_is_refused_from_the_very_next_call() -> None:
    rig = BotRig()
    _, issued = await issued_token(rig)
    await rig.verify_bot_token.execute(issued.secret)

    await rig.revoke_bot_token.execute(issued.token.prefix)

    with pytest.raises(RevokedBotTokenError) as refused:
        await rig.verify_bot_token.execute(issued.secret)
    assert issued.secret not in str(refused.value)
    assert issubclass(RevokedBotTokenError, AuthenticationError)


@run_async
async def test_revoking_one_token_leaves_the_bots_other_tokens_working() -> None:
    rig = BotRig()
    bot, first = await issued_token(rig)
    second = await rig.issue_bot_token.execute(bot.id)

    await rig.revoke_bot_token.execute(first.token.prefix)

    caller = await rig.verify_bot_token.execute(second.secret)
    assert caller.principal.user_id == bot.id
    with pytest.raises(RevokedBotTokenError):
        await rig.verify_bot_token.execute(first.secret)


@run_async
async def test_a_refused_revoked_token_records_no_use() -> None:
    rig = BotRig()
    _, issued = await issued_token(rig)
    await rig.revoke_bot_token.execute(issued.token.prefix)

    with pytest.raises(RevokedBotTokenError):
        await rig.verify_bot_token.execute(issued.secret)

    assert (await stored(rig, issued)).last_used_at is None


async def store_token_of(rig: BotRig, user_id: UserId) -> str:
    """Store a token of ``user_id`` directly, as a damaged store could hold one."""
    new = rig.tokens.new_token()
    token = BotToken(
        id=BotTokenId("t-direct"),
        bot_id=user_id,
        label=None,
        prefix=new.prefix,
        token_hash=new.token_hash,
        created_at=NOW,
    )
    async with rig.unit_of_work() as uow:
        await uow.bot_tokens.add(token)
        await uow.commit()
    return new.secret


@pytest.mark.parametrize(
    "user_id", [UserId("ghost"), ALICE.id], ids=["no-such-user", "a-guest"]
)
@run_async
async def test_a_token_whose_bot_is_gone_or_is_no_bot_is_refused(
    user_id: UserId,
) -> None:
    rig = BotRig()
    secret = await store_token_of(rig, user_id)

    with pytest.raises(InvalidBotTokenError):
        await rig.verify_bot_token.execute(secret)


class LooseTokens:
    """A token repository whose lookup by hash matches any token, as a store with a
    loose collation could."""

    def __init__(self, inner: BotTokenRepository) -> None:
        self._inner = inner

    async def add(self, token: BotToken) -> None:
        await self._inner.add(token)

    async def by_hash(self, token_hash: TokenHash) -> BotToken | None:  # noqa: ARG002
        tokens = await self._inner.all()
        return tokens[0] if tokens else None

    async def by_prefix(self, prefix: str) -> BotToken | None:
        return await self._inner.by_prefix(prefix)

    async def all(self) -> tuple[BotToken, ...]:
        return await self._inner.all()

    async def revoke(self, token_id: BotTokenId, *, at: datetime) -> None:
        await self._inner.revoke(token_id, at=at)

    async def touch(self, token_id: BotTokenId, *, at: datetime) -> None:
        await self._inner.touch(token_id, at=at)


class LooseUnitOfWork(WrappedUnitOfWork):
    """A unit of work over a store that matches digests loosely."""

    @property
    def bot_tokens(self) -> BotTokenRepository:
        return LooseTokens(super().bot_tokens)


def loosely(inner: UnitOfWorkFactory) -> UnitOfWorkFactory:
    async def nothing() -> None:
        return None

    return lambda: LooseUnitOfWork(
        inner(), before_commit=nothing, after_commit=lambda: None
    )


@run_async
async def test_a_store_that_matches_a_digest_loosely_cannot_open_a_token() -> None:
    rig = BotRig(wrap=loosely)
    _, issued = await issued_token(rig)
    stranger = RandomTokenSource().new_token().secret

    caller = await rig.verify_bot_token.execute(issued.secret)
    assert caller.principal.kind is UserKind.BOT
    with pytest.raises(InvalidBotTokenError):
        await rig.verify_bot_token.execute(stranger)


@run_async
async def test_no_refusal_shows_the_token_or_its_hash() -> None:
    rig = BotRig()
    _, issued = await issued_token(rig)
    stranger = RandomTokenSource().new_token()
    await rig.revoke_bot_token.execute(issued.token.prefix)

    refusals: list[Exception] = []
    for presented in (stranger.secret, issued.secret, "bgb_short"):
        try:
            await rig.verify_bot_token.execute(presented)
        except AuthenticationError as refusal:
            refusals.append(refusal)

    assert len(refusals) == 3
    for refused in refusals:
        shown = f"{refused} {refused!r}"
        for secret in (stranger.secret, issued.secret, issued.token.token_hash):
            assert secret not in shown
        assert issued.token.prefix not in shown
