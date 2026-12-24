"""The operator's use cases: register a bot, issue a token, list, revoke (spec BG-49,
F003 to F006, U003 to U005)."""

import dataclasses
import re
from datetime import timedelta

import pytest
from server_bots import BotRig
from server_builders import ALICE, NOW, RANDOM, run_async

from backgammon_server.application.bot_tokens import NewToken
from backgammon_server.application.errors import (
    BotNotFoundError,
    BotTokenNotFoundError,
    DuplicateIdError,
    InvalidBotNameError,
)
from backgammon_server.application.identity import Role, UserKind
from backgammon_server.application.ids import BotTokenId, TokenHash, UserId
from backgammon_server.application.operator_bots import MAX_NAME_LENGTH

SHAPE = re.compile(r"bgb_[A-Za-z0-9_-]{43}")


# --------------------------------------------------------------------- register


@run_async
async def test_a_registered_bot_is_a_player_of_kind_bot_owned_by_nobody() -> None:
    rig = BotRig()

    bot = await rig.register_bot.execute("Sparring Partner")

    assert bot.id == "user-1"
    assert bot.kind is UserKind.BOT
    assert bot.display_name == "Sparring Partner"
    assert bot.roles == frozenset({Role.PLAYER})
    assert bot.owner_id is None
    assert bot.created_at == NOW
    async with rig.unit_of_work() as uow:
        assert await uow.users.get(bot.id) == bot


@run_async
async def test_a_bots_name_is_stripped_and_may_repeat() -> None:
    rig = BotRig()

    first = await rig.register_bot.execute("  Twin \n")
    second = await rig.register_bot.execute("Twin")

    assert first.display_name == second.display_name == "Twin"
    assert first.id != second.id


@run_async
async def test_a_name_of_the_longest_length_is_accepted() -> None:
    bot = await BotRig().register_bot.execute("b" * MAX_NAME_LENGTH)

    assert len(bot.display_name) == MAX_NAME_LENGTH == 64


@pytest.mark.parametrize(
    "name",
    ["", "   ", "\n", "b" * 65, "two\nlines", "nul\x00", "bell\x07", "tab\there"],
    ids=repr,
)
@run_async
async def test_a_name_that_is_empty_too_long_or_not_printable_is_refused(
    name: str,
) -> None:
    rig = BotRig()

    with pytest.raises(InvalidBotNameError):
        await rig.register_bot.execute(name)

    async with rig.unit_of_work() as uow:
        assert [bot.id for bot in await uow.users.bots()] == [RANDOM.id]


# --------------------------------------------------------------------- issue


@run_async
async def test_issuing_returns_the_secret_once_and_stores_only_its_hash() -> None:
    rig = BotRig()
    bot = await rig.register_bot.execute("Sparring Partner")

    issued = await rig.issue_bot_token.execute(bot.id, label="laptop")

    assert SHAPE.fullmatch(issued.secret)
    token = issued.token
    assert token.id == BotTokenId("token-1")
    assert token.bot_id == bot.id
    assert token.label == "laptop"
    assert token.prefix == issued.secret[:12]
    assert token.token_hash == rig.tokens.fingerprint(issued.secret)
    assert (token.created_at, token.last_used_at, token.revoked_at) == (NOW, None, None)
    async with rig.unit_of_work() as uow:
        stored = await uow.bot_tokens.by_prefix(token.prefix)
    assert stored == token
    assert issued.secret not in repr(dataclasses.astuple(token))
    assert issued.secret not in repr(stored)


@run_async
async def test_a_bot_may_hold_several_tokens_each_of_its_own() -> None:
    rig = BotRig()
    bot = await rig.register_bot.execute("Sparring Partner")

    first = await rig.issue_bot_token.execute(bot.id)
    second = await rig.issue_bot_token.execute(bot.id, label="ci")

    assert first.secret != second.secret
    assert first.token.prefix != second.token.prefix
    assert first.token.label is None
    assert second.token.label == "ci"


@pytest.mark.parametrize(
    ("label", "expected"), [("  ci  ", "ci"), ("", None), ("   ", None), (None, None)]
)
@run_async
async def test_a_label_is_stripped_and_a_blank_one_is_no_label(
    label: str | None, expected: str | None
) -> None:
    rig = BotRig()
    bot = await rig.register_bot.execute("Sparring Partner")

    issued = await rig.issue_bot_token.execute(bot.id, label=label)

    assert issued.token.label == expected


@pytest.mark.parametrize("label", ["l" * 65, "two\nlines", "nul\x00"], ids=repr)
@run_async
async def test_a_label_that_is_too_long_or_not_printable_is_refused(
    label: str,
) -> None:
    rig = BotRig()
    bot = await rig.register_bot.execute("Sparring Partner")

    with pytest.raises(InvalidBotNameError):
        await rig.issue_bot_token.execute(bot.id, label=label)

    async with rig.unit_of_work() as uow:
        assert await uow.bot_tokens.all() == ()


@run_async
async def test_a_token_is_issued_to_a_bot_the_server_holds_and_to_no_one_else() -> None:
    rig = BotRig()

    with pytest.raises(BotNotFoundError, match="no bot has this id"):
        await rig.issue_bot_token.execute(UserId("ghost"))
    with pytest.raises(BotNotFoundError, match="no bot has this id"):
        await rig.issue_bot_token.execute(ALICE.id)

    async with rig.unit_of_work() as uow:
        assert await uow.bot_tokens.all() == ()


@run_async
async def test_a_built_in_bot_holds_no_token() -> None:
    rig = BotRig()

    with pytest.raises(BotNotFoundError, match="built-in"):
        await rig.issue_bot_token.execute(RANDOM.id)

    async with rig.unit_of_work() as uow:
        assert await uow.bot_tokens.all() == ()


class RepeatedToken:
    """A token source that makes the very same token every time."""

    def new_token(self) -> NewToken:
        return NewToken(
            secret="bgb_" + "r" * 43, prefix="bgb_rrrrrrrr", token_hash=TokenHash("h")
        )

    def fingerprint(self, presented: str) -> TokenHash | None:  # noqa: ARG002
        return TokenHash("h")


@run_async
async def test_a_prefix_that_is_taken_fails_the_issue_and_stores_nothing_more() -> None:
    rig = BotRig(tokens=RepeatedToken())
    bot = await rig.register_bot.execute("Sparring Partner")
    first = await rig.issue_bot_token.execute(bot.id)

    with pytest.raises(DuplicateIdError):
        await rig.issue_bot_token.execute(bot.id)

    async with rig.unit_of_work() as uow:
        assert await uow.bot_tokens.all() == (first.token,)


# --------------------------------------------------------------------- list


@run_async
async def test_with_no_outside_bot_only_the_built_in_one_is_listed() -> None:
    entries = await BotRig().list_bots.execute()

    assert [(entry.bot, entry.tokens, entry.built_in) for entry in entries] == [
        (RANDOM, (), True)
    ]


@run_async
async def test_each_bot_is_listed_with_its_tokens_revoked_ones_included() -> None:
    rig = BotRig()
    first = await rig.register_bot.execute("First")
    rig.clock.advance(timedelta(hours=1))
    second = await rig.register_bot.execute("Second")
    old = await rig.issue_bot_token.execute(first.id, label="old")
    rig.clock.advance(timedelta(minutes=5))
    new = await rig.issue_bot_token.execute(first.id, label="new")
    await rig.revoke_bot_token.execute(old.token.prefix)

    entries = await rig.list_bots.execute()

    assert [(entry.bot.display_name, entry.built_in) for entry in entries] == [
        ("Bot-Random", True),
        ("First", False),
        ("Second", False),
    ]
    assert [entry.tokens for entry in entries] == [
        (),
        (
            dataclasses.replace(
                old.token, revoked_at=NOW + timedelta(hours=1, minutes=5)
            ),
            new.token,
        ),
        (),
    ]
    assert second.id == entries[2].bot.id


# --------------------------------------------------------------------- revoke


@run_async
async def test_a_token_is_revoked_by_its_display_prefix() -> None:
    rig = BotRig()
    bot = await rig.register_bot.execute("Sparring Partner")
    issued = await rig.issue_bot_token.execute(bot.id)
    rig.clock.advance(timedelta(minutes=3))

    revoked = await rig.revoke_bot_token.execute(issued.token.prefix)

    assert revoked == dataclasses.replace(
        issued.token, revoked_at=NOW + timedelta(minutes=3)
    )
    async with rig.unit_of_work() as uow:
        assert await uow.bot_tokens.by_prefix(issued.token.prefix) == revoked


@run_async
async def test_revoking_twice_keeps_the_first_revocation() -> None:
    rig = BotRig()
    bot = await rig.register_bot.execute("Sparring Partner")
    issued = await rig.issue_bot_token.execute(bot.id)
    first = await rig.revoke_bot_token.execute(issued.token.prefix)
    rig.clock.advance(timedelta(hours=2))

    again = await rig.revoke_bot_token.execute(issued.token.prefix)

    assert again == first
    assert again.revoked_at == NOW


@run_async
async def test_revoking_one_token_leaves_the_others_of_the_bot_alone() -> None:
    rig = BotRig()
    bot = await rig.register_bot.execute("Sparring Partner")
    kept = await rig.issue_bot_token.execute(bot.id)
    dropped = await rig.issue_bot_token.execute(bot.id)

    await rig.revoke_bot_token.execute(dropped.token.prefix)

    async with rig.unit_of_work() as uow:
        assert await uow.bot_tokens.by_prefix(kept.token.prefix) == kept.token


@run_async
async def test_an_unknown_prefix_is_refused_without_being_echoed() -> None:
    rig = BotRig()
    bot = await rig.register_bot.execute("Sparring Partner")
    issued = await rig.issue_bot_token.execute(bot.id)

    for presented in ("bgb_unknown0", "", issued.secret, issued.token.prefix[:8]):
        with pytest.raises(BotTokenNotFoundError) as refused:
            await rig.revoke_bot_token.execute(presented)
        assert presented not in str(refused.value) or presented == ""

    async with rig.unit_of_work() as uow:
        assert await uow.bot_tokens.all() == (issued.token,)
