"""The operator's command line: ``backgammon-bots`` (spec BG-49, S001, U007, I004).

The first tests run the commands over an in-memory store, with captured output: what
each prints, on which stream, and with which status. The last ones run ``main`` against
PostgreSQL, from the environment, the way the operator does.
"""

import asyncio
import re
from datetime import timedelta
from importlib.metadata import entry_points

import pytest
from server_builders import NOW, RANDOM, run_async
from server_fakes import CountingIds, ManualClock

from backgammon_server.application import (
    InvalidBotTokenError,
    MatchId,
    NewToken,
    RevokedBotTokenError,
    TokenHash,
    TokenSource,
    VerifyBotToken,
)
from backgammon_server.bots_cli import build_parser, execute, main
from backgammon_server.infrastructure.clock import SystemClock
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.postgres import PostgresDatabase
from backgammon_server.infrastructure.tokens import RandomTokenSource
from backgammon_server.main import Operator, build_operator

SHAPE = re.compile(r"bgb_[A-Za-z0-9_-]{43}")
HIDDEN = "s3cret-pw"
"""A password that no message may show."""


class FixedTokens:
    """A token source that makes the very same token every time."""

    def __init__(self) -> None:
        self._token = RandomTokenSource().new_token()

    def new_token(self) -> NewToken:
        return self._token

    def fingerprint(self, presented: str) -> TokenHash | None:
        return RandomTokenSource().fingerprint(presented)


class Rig:
    """An operator over memory, with a manual clock and counted ids."""

    def __init__(self, tokens: TokenSource | None = None) -> None:
        self.clock = ManualClock(NOW)
        self.operator: Operator = build_operator(
            database=InMemoryDatabase(),
            clock=self.clock,
            ids=CountingIds(),
            tokens=tokens,
        )
        self.tokens = RandomTokenSource()

    def run(self, *argv: str) -> int:
        """Run one command and return its status."""
        arguments = build_parser().parse_args(argv)
        return asyncio.run(execute(self.operator, arguments))

    def verify(self, secret: str) -> object:
        """Verify a token as the Bot API will."""
        verifier = VerifyBotToken(
            unit_of_work=self.operator.database.unit_of_work,
            clock=self.clock,
            tokens=self.tokens,
        )
        return asyncio.run(verifier.execute(secret))


def secret_of(out: str) -> str:
    """Read the token that ``issue`` printed."""
    assert SHAPE.fullmatch(out.strip()), out
    return out.strip()


# --------------------------------------------------------------------- create


def test_create_registers_a_bot_and_prints_its_id(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()

    status = rig.run("create", "Sparring Partner")

    printed = capsys.readouterr()
    assert status == 0
    assert printed.err == ""
    assert printed.out == (
        'Created the bot "Sparring Partner" with id user-1.\n'
        "Issue it a token with: backgammon-bots issue user-1\n"
    )


def test_create_joins_a_name_given_in_several_words(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status = Rig().run("create", "Sparring", "Partner")

    assert status == 0
    assert 'Created the bot "Sparring Partner"' in capsys.readouterr().out


def test_create_refuses_a_name_that_is_empty_with_a_message_and_status_1(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status = Rig().run("create", "   ")

    printed = capsys.readouterr()
    assert status == 1
    assert printed.out == ""
    assert printed.err.startswith("backgammon-bots: a bot's name is empty")


# --------------------------------------------------------------------- issue


def test_issue_prints_the_token_alone_on_standard_output_and_advice_on_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    rig.run("create", "Sparring Partner")
    capsys.readouterr()

    status = rig.run("issue", "user-1", "--label", "laptop")

    printed = capsys.readouterr()
    secret = secret_of(printed.out)
    assert status == 0
    assert printed.out == f"{secret}\n"
    assert secret not in printed.err
    assert 'label "laptop"' in printed.err
    assert f"prefix {secret[:12]}" in printed.err
    assert "shown once" in printed.err
    assert "only its SHA-256 hash is stored" in printed.err
    assert f"backgammon-bots revoke {secret[:12]}" in printed.err


def test_issue_stores_only_the_hash_of_the_token_it_printed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    rig.run("create", "Sparring Partner")
    rig.run("issue", "user-1")
    secret = secret_of(capsys.readouterr().out.splitlines()[-1])

    async def stored() -> str:
        async with rig.operator.database.unit_of_work() as uow:
            (token,) = await uow.bot_tokens.all()
        assert secret not in repr(token) + str(token)
        assert token.label is None
        return token.token_hash

    assert asyncio.run(stored()) == rig.tokens.fingerprint(secret)


def test_each_issue_prints_a_token_of_its_own(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    rig.run("create", "Sparring Partner")
    capsys.readouterr()

    rig.run("issue", "user-1")
    first = secret_of(capsys.readouterr().out)
    rig.run("issue", "user-1")
    second = secret_of(capsys.readouterr().out)

    assert first != second


def test_issue_refuses_an_unknown_bot_without_echoing_what_was_given(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    pasted = RandomTokenSource().new_token().secret

    status = rig.run("issue", pasted)

    printed = capsys.readouterr()
    assert status == 1
    assert printed.out == ""
    assert printed.err.startswith("backgammon-bots: no bot has this id")
    assert "backgammon-bots list" in printed.err
    assert pasted not in printed.err


def test_issue_refuses_a_built_in_bot(capsys: pytest.CaptureFixture[str]) -> None:
    status = Rig().run("issue", "bot-random")

    printed = capsys.readouterr()
    assert status == 1
    assert printed.out == ""
    assert "bot-random is a built-in bot" in printed.err


def test_issue_refuses_a_label_that_is_too_long(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    rig.run("create", "Sparring Partner")
    capsys.readouterr()

    status = rig.run("issue", "user-1", "--label", "l" * 65)

    printed = capsys.readouterr()
    assert status == 1
    assert printed.out == ""
    assert "at most 64 characters" in printed.err


def test_issue_says_to_try_again_when_the_prefix_is_taken(
    capsys: pytest.CaptureFixture[str],
) -> None:
    tokens = FixedTokens()
    rig = Rig(tokens)
    rig.run("create", "Sparring Partner")
    assert rig.run("issue", "user-1") == 0
    capsys.readouterr()

    status = rig.run("issue", "user-1")

    printed = capsys.readouterr()
    assert status == 1
    assert printed.out == ""
    assert "prefix already exists" in printed.err
    assert "run the command again" in printed.err
    assert tokens.new_token().secret not in printed.err


# --------------------------------------------------------------------- list


def test_list_shows_the_built_in_bot_and_how_to_register_an_outside_one(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status = Rig().run("list")

    printed = capsys.readouterr()
    assert status == 0
    assert printed.err == ""
    assert printed.out == (
        "No outside bot is registered yet. Register one with: "
        "backgammon-bots create NAME\n"
    )


def test_list_shows_each_bot_with_its_tokens_and_never_a_secret(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    rig.run("create", "Sparring Partner")
    rig.run("create", "Idle")
    rig.run("issue", "user-1", "--label", "laptop")
    first = secret_of(capsys.readouterr().out.splitlines()[-1])
    rig.clock.advance(timedelta(hours=1))
    rig.run("issue", "user-1")
    second = secret_of(capsys.readouterr().out.splitlines()[-1])
    rig.verify(first)
    rig.clock.advance(timedelta(hours=1))
    rig.run("revoke", second[:12])
    capsys.readouterr()

    status = rig.run("list")

    printed = capsys.readouterr()
    assert status == 0
    assert printed.err == ""
    assert first not in printed.out
    assert second not in printed.out
    assert printed.out.splitlines() == [
        "user-1  Sparring Partner",
        f"    {first[:12]}  laptop  created 2026-12-24 12:00 UTC  "
        "last used 2026-12-24 13:00 UTC  active",
        f"    {second[:12]}  -  created 2026-12-24 13:00 UTC  "
        "last used never  revoked 2026-12-24 14:00 UTC",
        "user-2  Idle  (no token yet)",
    ]


@run_async
async def test_list_marks_the_built_in_bot_which_holds_no_token(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    async with rig.operator.database.unit_of_work() as uow:
        await uow.users.add(RANDOM)
        await uow.commit()

    status = await execute(rig.operator, build_parser().parse_args(["list"]))

    printed = capsys.readouterr()
    assert status == 0
    assert printed.out.splitlines()[0] == (
        "bot-random  Bot-Random  (built-in: plays inside the server, holds no token)"
    )


# --------------------------------------------------------------------- revoke


def test_revoke_refuses_the_token_from_then_on(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    rig.run("create", "Sparring Partner")
    rig.run("issue", "user-1", "--label", "laptop")
    secret = secret_of(capsys.readouterr().out.splitlines()[-1])
    assert rig.verify(secret) is not None
    capsys.readouterr()

    status = rig.run("revoke", secret[:12])

    printed = capsys.readouterr()
    assert status == 0
    assert printed.err == ""
    assert printed.out == (
        f'Revoked {secret[:12]} (label "laptop") of bot user-1: '
        "the server refuses it from now on.\n"
    )
    with pytest.raises(RevokedBotTokenError):
        rig.verify(secret)


def test_revoking_again_keeps_the_first_revocation(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    rig.run("create", "Sparring Partner")
    rig.run("issue", "user-1")
    secret = secret_of(capsys.readouterr().out.splitlines()[-1])
    rig.run("revoke", secret[:12])
    rig.clock.advance(timedelta(days=2))
    capsys.readouterr()

    status = rig.run("revoke", secret[:12])

    assert status == 0
    assert f"Revoked {secret[:12]} of bot user-1" in capsys.readouterr().out
    rig.run("list")
    assert "revoked 2026-12-24 12:00 UTC" in capsys.readouterr().out


@pytest.mark.parametrize("given", ["bgb_unknown0", "Q9Q9"])
def test_revoke_refuses_an_unknown_prefix_without_echoing_it(
    capsys: pytest.CaptureFixture[str], given: str
) -> None:
    status = Rig().run("revoke", given)

    printed = capsys.readouterr()
    assert status == 1
    assert printed.out == ""
    assert printed.err.startswith("backgammon-bots: no bot token has this prefix")
    assert given not in printed.err


def test_revoke_refuses_a_whole_token_without_echoing_it(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    rig.run("create", "Sparring Partner")
    rig.run("issue", "user-1")
    secret = secret_of(capsys.readouterr().out.splitlines()[-1])

    status = rig.run("revoke", secret)

    printed = capsys.readouterr()
    assert status == 1
    assert secret not in printed.out + printed.err
    assert rig.verify(secret) is not None


# --------------------------------------------------------------------- match


def a_pair(rig: Rig, capsys: pytest.CaptureFixture[str]) -> None:
    """Register two outside bots, user-1 and user-2, each with a token, and clear the
    output."""
    rig.run("create", "Sparring Partner")
    rig.run("create", "Claude Code")
    rig.run("issue", "user-1")
    rig.run("issue", "user-2")
    capsys.readouterr()


async def seed_random(rig: Rig) -> None:
    """Store the built-in Random bot, which the server seeds when it starts."""
    async with rig.operator.database.unit_of_work() as uow:
        await uow.users.add(RANDOM)
        await uow.commit()


def stored_matches(rig: Rig) -> tuple[MatchId, ...]:
    """Return the ids of the matches the store holds."""

    async def unfinished() -> tuple[MatchId, ...]:
        async with rig.operator.database.unit_of_work() as uow:
            return await uow.matches.unfinished()

    return asyncio.run(unfinished())


def test_match_sets_up_a_match_between_two_outside_bots_and_says_what_to_run(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    a_pair(rig, capsys)

    status = rig.run("match", "user-1", "user-2")

    printed = capsys.readouterr()
    assert status == 0
    assert printed.err == ""
    assert printed.out == (
        "Set up match match-1: Sparring Partner (user-1) as White against "
        "Claude Code (user-2) as Black, to 3 points.\n"
        "Nothing starts until the bots connect: each finds the match in "
        "GET /api/v1/bot/matches and in its decisions. The opening roll decides "
        "who moves first.\n"
        "Sparring Partner (user-1): start the bot with its own token; it reads "
        "match-1 with GET /api/v1/bot/matches/match-1/detail.\n"
        "Claude Code (user-2): start the bot with its own token; it reads "
        "match-1 with GET /api/v1/bot/matches/match-1/detail.\n"
    )
    assert stored_matches(rig) == ("match-1",)


def test_match_with_a_built_in_bot_needs_nothing_run_for_the_built_in_one(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    asyncio.run(seed_random(rig))
    a_pair(rig, capsys)

    status = rig.run("match", "bot-random", "user-1", "--length", "5")

    printed = capsys.readouterr()
    assert status == 0
    assert printed.out.splitlines()[0] == (
        "Set up match match-1: Bot-Random (bot-random) as White against "
        "Sparring Partner (user-1) as Black, to 5 points."
    )
    assert printed.out.splitlines()[2:] == [
        "Bot-Random (bot-random): a built-in bot; it plays inside the server, and "
        "nothing is run for it.",
        "Sparring Partner (user-1): start the bot with its own token; it reads "
        "match-1 with GET /api/v1/bot/matches/match-1/detail.",
    ]


def test_match_says_which_bot_has_no_token_yet(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    rig.run("create", "Sparring Partner")
    rig.run("create", "Idle")
    rig.run("issue", "user-1")
    capsys.readouterr()

    status = rig.run("match", "user-1", "user-2")

    printed = capsys.readouterr()
    assert status == 0
    assert printed.out.splitlines()[3] == (
        "Idle (user-2): it has no token yet; issue one with: "
        "backgammon-bots issue user-2, then start the bot; it reads "
        "match-1 with GET /api/v1/bot/matches/match-1/detail."
    )


@pytest.mark.parametrize(
    ("options", "format_"),
    [
        ([], "to 3 points"),
        (["--length", "1"], "to 1 point"),
        (["--length", "64"], "to 64 points"),
        (["--money"], "a money session"),
        (["--jacoby"], "a money session with the Jacoby rule"),
    ],
)
def test_match_names_the_format_it_set_up(
    capsys: pytest.CaptureFixture[str], options: list[str], format_: str
) -> None:
    rig = Rig()
    a_pair(rig, capsys)

    status = rig.run("match", "user-1", "user-2", *options)

    first = capsys.readouterr().out.splitlines()[0]
    assert status == 0
    assert first.endswith(f"as Black, {format_}.")


@pytest.mark.parametrize(
    "options",
    [
        ["--length", "0"],
        ["--length", "65"],
        ["--length", "many"],
        ["--length", "3", "--money"],
        ["--money", "--jacoby"],
        ["--length", "3", "--jacoby"],
    ],
)
def test_match_refuses_a_format_that_cannot_be_played_as_a_usage_error(
    options: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as raised:
        main(["match", "user-1", "user-2", *options], environ={})

    assert raised.value.code == 2
    assert "usage: backgammon-bots match" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("white", "black", "message"),
    [
        ("user-1", "user-1", "a bot does not play itself"),
        ("user-1", "user-9", "no bot has this id"),
        ("user-9", "user-1", "no bot has this id"),
    ],
    ids=["itself", "unknown-black", "unknown-white"],
)
def test_match_refuses_what_it_cannot_set_up_and_stores_nothing(
    capsys: pytest.CaptureFixture[str], white: str, black: str, message: str
) -> None:
    rig = Rig()
    asyncio.run(seed_random(rig))
    a_pair(rig, capsys)

    status = rig.run("match", white, black)

    printed = capsys.readouterr()
    assert status == 1
    assert printed.out == ""
    assert printed.err.startswith(f"backgammon-bots: {message}")
    assert stored_matches(rig) == ()


def test_match_refuses_a_person_and_a_pasted_token_without_echoing_either(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    a_pair(rig, capsys)
    pasted = RandomTokenSource().new_token().secret

    status = rig.run("match", "user-1", pasted)

    printed = capsys.readouterr()
    assert status == 1
    assert pasted not in printed.out + printed.err
    assert "backgammon-bots list" in printed.err


def test_match_refuses_a_retired_bot_and_says_how_to_bring_it_back(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    a_pair(rig, capsys)
    rig.run("list")
    prefix = capsys.readouterr().out.splitlines()[1].split()[0]
    rig.run("revoke", prefix)
    capsys.readouterr()

    status = rig.run("match", "user-1", "user-2")

    printed = capsys.readouterr()
    assert status == 1
    assert printed.out == ""
    assert "every token of" in printed.err
    assert "backgammon-bots issue user-1" in printed.err
    assert stored_matches(rig) == ()


# --------------------------------------------------------------------- arguments


def test_a_command_is_needed(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as raised:
        main([], environ={})

    assert raised.value.code == 2
    assert "usage: backgammon-bots" in capsys.readouterr().err


@pytest.mark.parametrize(
    "argv",
    [
        ["frobnicate"],
        ["create"],
        ["issue"],
        ["revoke"],
        ["issue", "a", "b"],
        ["match"],
        ["match", "a"],
        ["match", "a", "b", "c"],
    ],
)
def test_arguments_that_make_no_command_are_a_usage_error(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as raised:
        main(argv, environ={})

    assert raised.value.code == 2
    assert "usage: backgammon-bots" in capsys.readouterr().err


def test_help_names_the_commands(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as raised:
        main(["--help"], environ={})

    help_text = capsys.readouterr().out
    assert raised.value.code == 0
    for command in (
        "create",
        "issue",
        "list",
        "revoke",
        "match",
        "snippets",
        "BG_DATABASE_URL",
    ):
        assert command in help_text


# ---------------------------------------------------------------------- snippets


def test_snippets_print_one_for_the_sdk_and_one_for_the_mcp_server(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status = main(["snippets"], environ={})

    printed = capsys.readouterr()
    assert status == 0
    assert printed.err == ""
    assert "from backgammon_bot import" in printed.out
    assert 'os.environ["BG_BOT_TOKEN"]' in printed.out
    assert (
        "claude mcp add --env BG_BOT_TOKEN=YOUR_BOT_TOKEN "
        "--env BG_SERVER_URL=http://localhost:8000 backgammon -- uv run backgammon-mcp"
    ) in printed.out
    assert "owner" in printed.out  # registering a server is the owner's decision


def test_snippets_put_the_servers_address_in_both_commands(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status = main(["snippets", "--server-url", "https://bg.example.org/"], environ={})

    out = capsys.readouterr().out
    assert status == 0
    assert "export BG_SERVER_URL=https://bg.example.org\n" in out
    assert "--env BG_SERVER_URL=https://bg.example.org backgammon --" in out
    assert "localhost" not in out


def test_snippets_quote_an_address_the_shell_would_split(
    capsys: pytest.CaptureFixture[str],
) -> None:
    main(["snippets", "--server-url", "http://bg.example.org/a&b"], environ={})

    out = capsys.readouterr().out
    assert "export BG_SERVER_URL='http://bg.example.org/a&b'\n" in out


@pytest.mark.parametrize(
    "address", ["bg.example.org", "ftp://bg.example.org", "http://"]
)
def test_snippets_refuse_an_address_that_is_not_http_as_a_usage_error(
    address: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as raised:
        main(["snippets", "--server-url", address], environ={})

    assert raised.value.code == 2
    assert "http:// or https://" in capsys.readouterr().err


def test_snippets_never_hold_a_token_and_need_no_database(
    capsys: pytest.CaptureFixture[str],
) -> None:
    secret = RandomTokenSource().new_token().secret
    environ = {"BG_BOT_TOKEN": secret, "BG_DATABASE_URL": "not even a url"}

    status = main(["snippets"], environ=environ)

    out = capsys.readouterr().out
    assert status == 0
    assert secret not in out
    assert SHAPE.search(out) is None
    assert "YOUR_BOT_TOKEN" in out


def test_the_command_is_installed_as_backgammon_bots() -> None:
    (script,) = entry_points(group="console_scripts", name="backgammon-bots")

    assert script.value == "backgammon_server.bots_cli:main"


# --------------------------------------------------------------------- the database


def test_without_a_database_url_every_command_is_refused_and_says_why(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status = main(["list"], environ={})

    printed = capsys.readouterr()
    assert status == 1
    assert printed.out == ""
    assert printed.err.startswith("backgammon-bots: BG_DATABASE_URL is not set")
    assert "in memory" in printed.err
    assert "make db-up" in printed.err


def test_a_url_that_names_another_database_is_refused_without_being_echoed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status = main(
        ["list"], environ={"BG_DATABASE_URL": f"mysql://u:{HIDDEN}@db.example/games"}
    )

    printed = capsys.readouterr()
    assert status == 1
    assert printed.out == ""
    assert "BG_DATABASE_URL" in printed.err
    assert HIDDEN not in printed.err


def test_a_setting_that_is_not_valid_is_refused(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status = main(["list"], environ={"BG_ENV": "elsewhere"})

    printed = capsys.readouterr()
    assert status == 1
    assert printed.err.startswith("backgammon-bots: the server cannot run with")
    assert "BG_ENV" in printed.err


def test_a_database_that_cannot_be_reached_is_refused_without_its_password(
    capsys: pytest.CaptureFixture[str],
) -> None:
    url = f"postgresql://backgammon:{HIDDEN}@127.0.0.1:1/games"

    status = main(["list"], environ={"BG_DATABASE_URL": url})

    printed = capsys.readouterr()
    assert status == 1
    assert printed.err.startswith("backgammon-bots: the database failed")
    assert "BG_DATABASE_URL" in printed.err
    assert HIDDEN not in printed.err + printed.out


def test_a_database_that_is_not_migrated_names_the_migration(
    empty_database_url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    status = main(["list"], environ={"BG_DATABASE_URL": empty_database_url})

    printed = capsys.readouterr()
    assert status == 1
    assert printed.err.startswith("backgammon-bots: the database failed")
    assert "backgammon-db upgrade head" in printed.err


async def verify_over_a_new_connection(url: str, secret: str) -> None:
    """Verify ``secret`` as a server process would: through its own connection."""
    database = PostgresDatabase(url)
    try:
        verifier = VerifyBotToken(
            unit_of_work=database.unit_of_work,
            clock=SystemClock(),
            tokens=RandomTokenSource(),
        )
        await verifier.execute(secret)
    finally:
        await database.dispose()


def test_the_operator_issues_a_token_the_server_accepts_until_the_operator_revokes_it(
    database_url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    environ = {"BG_DATABASE_URL": database_url}

    assert main(["create", "Sparring Partner"], environ=environ) == 0
    created = capsys.readouterr().out
    bot_id = re.search(r"with id (\S+)\.", created)
    assert bot_id is not None

    assert main(["issue", bot_id[1], "--label", "ci"], environ=environ) == 0
    secret = secret_of(capsys.readouterr().out)

    asyncio.run(verify_over_a_new_connection(database_url, secret))

    assert main(["list"], environ=environ) == 0
    listing = capsys.readouterr().out
    assert f"{bot_id[1]}  Sparring Partner" in listing
    assert f"{secret[:12]}  ci" in listing
    assert "last used 20" in listing
    assert secret not in listing

    assert main(["revoke", secret[:12]], environ=environ) == 0
    assert "Revoked" in capsys.readouterr().out

    with pytest.raises(RevokedBotTokenError):
        asyncio.run(verify_over_a_new_connection(database_url, secret))
    with pytest.raises(InvalidBotTokenError):
        asyncio.run(
            verify_over_a_new_connection(
                database_url, RandomTokenSource().new_token().secret
            )
        )
    assert main(["list"], environ=environ) == 0
    assert "revoked 20" in capsys.readouterr().out
