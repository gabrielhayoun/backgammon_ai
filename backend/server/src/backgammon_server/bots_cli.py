"""The ``backgammon-bots`` command: the operator's tool for outside bots (BG-49).

The operator is whoever runs the server (ADR-010). Being able to run this command where
the server runs, against its database, is the credential: no HTTP request can register a
bot or issue a token. The commands::

    backgammon-bots create NAME            # register an outside bot; prints its id
    backgammon-bots issue BOT [--label L]  # issue a token: printed once, never again
    backgammon-bots list                   # the bots, and their tokens by prefix
    backgammon-bots revoke PREFIX          # the server refuses the token at once
    backgammon-bots match WHITE BLACK      # set up a match between two bots (BG-60)
    backgammon-bots snippets               # copy-ready snippets: SDK and MCP (BG-62)
    backgammon-bots llm off|on|status|clean-up   # the paid models' guards (BG-65)

``match`` is how two bots meet (ADR-010): people are never matched with outside bots,
and outside bots never challenge each other, so the operator, who runs the server, says
which two play: an outside bot and a built-in one, or two outside bots. The format is
``--length N`` (to N points, 3 by default), ``--money`` or ``--jacoby`` (a money
session, with the Jacoby rule). The match waits for its bots to connect: each finds it
in its list of matches and in its decisions.

``llm`` is the operator's hand on the paid models, the Claude bots and the ChatGPT bots
(BG-65, BG-84): ``llm off`` turns the kill switch on, so that no paid model plays, and
the server stops offering Claude and ChatGPT within a few seconds while running matches
fall back to the heuristic bot; ``llm on`` turns it off again; ``llm status`` shows the
switch and what the calls of the UTC day have cost, per model, beside this
environment's ``BG_LLM_DAILY_BUDGET_USD``, and says so when ``BG_OPENAI_KILL_SWITCH``
keeps the ChatGPT bots off; ``llm clean-up`` removes the records older than
``BG_LLM_USAGE_RETENTION_DAYS``.

``snippets`` prints what an operator copies to connect a bot: a Python SDK bot and the
command that registers the MCP server in Claude Code (FR-316, US-20). It has a
placeholder where the token goes and never a real one, since it reads no database and
no token.

The other commands work on the database ``BG_DATABASE_URL`` names, and refuse without
it: the in-memory store lives inside the server's process, which no command can reach.

``issue`` writes the token alone on standard output, and its advice on standard error,
so that ``TOKEN=$(backgammon-bots issue ID)`` captures just the secret. Nothing else
ever shows a token: ``list`` shows prefixes, and no message repeats what the operator
typed, since a token pasted by mistake would land in a terminal's scrollback. Status 0
means done, 1 a refusal (the message is on standard error), 2 a mistake in the
arguments.

The composition root wires the use cases
(:func:`~backgammon_server.main.build_operator`); this module owns the arguments, the
output and the status.
"""

import argparse
import asyncio
import json
import os
import shlex
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Final
from urllib.parse import urlsplit

from backgammon_engine import MatchSettings
from backgammon_server.application import (
    MAX_MATCH_LENGTH,
    ApplicationError,
    DuplicateIdError,
    LlmStatus,
    OperatorMatch,
    Player,
    UserId,
)
from backgammon_server.main import (
    Operator,
    Settings,
    SettingsError,
    StorageError,
    build_operator,
    close_operator,
    database_for,
)

__all__ = [
    "DEFAULT_LENGTH",
    "DEFAULT_SERVER_URL",
    "PROGRAM",
    "build_parser",
    "execute",
    "main",
    "snippets",
]

PROGRAM: Final = "backgammon-bots"
"""The command's name, which prefixes its messages."""

DEFAULT_LENGTH: Final = 3
"""How many points a match to points is played to unless the operator says."""

DEFAULT_SERVER_URL: Final = "http://localhost:8000"
"""The address the snippets name unless the operator gives another: ``make api``."""

LLM_ACTIONS: Final = ("off", "on", "status", "clean-up")
"""What ``backgammon-bots llm`` does: turn the paid models off or on, show their
status, or clean up their old records."""

_PLACEHOLDER: Final = "YOUR_BOT_TOKEN"
"""Where a snippet takes the token: the operator pastes what ``issue`` printed."""

_SDK_BOT: Final = """\
import asyncio
import os
import random

from backgammon_bot import Bot, BotClient, BotMatchRequest, BotRunner, MatchToPoints


class RandomBot(Bot):
    async def choose_play(self, decision):
        return random.choice(decision.plays)


async def main():
    url = os.environ.get("BG_SERVER_URL", __SERVER_URL__)
    async with BotClient(url, os.environ["BG_BOT_TOKEN"]) as client:
        runner = BotRunner(RandomBot(), client, client.socket())
        match = MatchToPoints(type="match", length=3)
        request = BotMatchRequest(opponent="bot-random", format=match)
        for result in await runner.play_matches(request, count=1):
            print(result)


asyncio.run(main())
"""

_NO_DATABASE: Final = (
    "BG_DATABASE_URL is not set. These commands change the server's database, and a "
    "server without one keeps everything in memory, inside its own process, where no "
    "command can reach it. Locally, run `make db-up`, export the URL it prints, and "
    "run `make db-migrate`; in the Compose stack, run the command in the app "
    f"container: `docker compose exec app {PROGRAM} ...`."
)
_STORAGE_HINT: Final = (
    "check BG_DATABASE_URL, and that `backgammon-db upgrade head` has run"
)


def build_parser() -> argparse.ArgumentParser:
    """Return the command line's parser: one sub-command for each operator action."""
    parser = argparse.ArgumentParser(
        prog=PROGRAM,
        description=(
            "Register outside bots and manage their Bearer tokens. The commands work "
            "on the database BG_DATABASE_URL names."
        ),
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    create = commands.add_parser(
        "create", help="register an outside bot and print its id"
    )
    create.add_argument("name", nargs="+", help="the name other players see")
    issue = commands.add_parser(
        "issue",
        help="issue a token for a bot: printed once, and only its hash is stored",
    )
    issue.add_argument("bot", help="the bot's id, as `create` and `list` print it")
    issue.add_argument("--label", "-l", help="what to call the token, such as laptop")
    commands.add_parser("list", help="list the bots and their tokens by prefix")
    revoke = commands.add_parser(
        "revoke", help="revoke a token: the server refuses it from then on"
    )
    revoke.add_argument("prefix", help="the token's prefix, as `list` shows it")
    match = commands.add_parser(
        "match",
        help="set up a match between two bots: they find it when they connect",
        description=(
            "Set up a match between two bots: an outside bot and a built-in one, or "
            "two outside bots. Colours only label the sides: the opening roll decides "
            "who moves first. The match waits for its bots to connect."
        ),
    )
    match.add_argument(
        "white", help="the bot that plays White: its id, as `list` shows"
    )
    match.add_argument("black", help="the bot that plays Black: its id")
    scoring = match.add_mutually_exclusive_group()
    scoring.add_argument(
        "--length",
        "-n",
        type=_points,
        metavar="N",
        help=f"play to N points, 1 to {MAX_MATCH_LENGTH} (the default is 3)",
    )
    scoring.add_argument(
        "--money",
        action="store_true",
        help="play a money session, without the Jacoby rule",
    )
    scoring.add_argument(
        "--jacoby",
        action="store_true",
        help="play a money session with the Jacoby rule",
    )
    snippets_command = commands.add_parser(
        "snippets",
        help="print copy-ready snippets for the Python SDK and the MCP server",
        description=(
            "Print the snippets an operator copies to connect a bot: one for the "
            "Python SDK and one that registers the MCP server in Claude Code. A "
            "placeholder stands where the token goes; the command reads no database "
            "and never prints a token."
        ),
    )
    snippets_command.add_argument(
        "--server-url",
        type=_server_url,
        default=DEFAULT_SERVER_URL,
        metavar="URL",
        help=f"where the bot reaches the server ({DEFAULT_SERVER_URL} by default)",
    )
    llm = commands.add_parser(
        "llm",
        help="turn the paid models (Claude and ChatGPT) off or on, or see their spend",
        description=(
            "The kill switch and the spend of the paid models, Claude and ChatGPT: off "
            "turns the switch on, so no paid model plays and running matches fall "
            "back to the heuristic bot within a few seconds; on turns it off again; "
            "status shows the switch and the UTC day's spend; clean-up removes the "
            "records older than BG_LLM_USAGE_RETENTION_DAYS."
        ),
    )
    llm.add_argument("action", choices=LLM_ACTIONS, help="what to do")
    return parser


def main(
    argv: Sequence[str] | None = None, *, environ: Mapping[str, str] | None = None
) -> int:
    """Run one command against the database of ``BG_DATABASE_URL``.

    :param argv: The arguments; the command line's by default.
    :param environ: The environment to read the ``BG_`` settings from; the process's by
        default.
    :return: The exit status: 0 when done, 1 when the command was refused.
    :raises SystemExit: With status 2 when the arguments make no command, and with 0
        after ``--help``.
    """
    arguments = build_parser().parse_args(argv)
    if arguments.command == "snippets":
        print(snippets(arguments.server_url), end="")
        return 0
    try:
        settings = Settings.from_environ(os.environ if environ is None else environ)
    except SettingsError as error:
        return _refuse(str(error))
    if settings.database_url is None:
        return _refuse(_NO_DATABASE)
    return asyncio.run(_on_database(settings, arguments))


async def execute(
    operator: Operator,
    arguments: argparse.Namespace,
    settings: Settings | None = None,
) -> int:
    """Carry out a parsed command with the operator's use cases.

    :param operator: The operator's use cases.
    :param arguments: What :func:`build_parser` parsed.
    :param settings: The settings ``llm status`` shows the budget of; those of an empty
        environment unless given.
    :return: The exit status: 0 when done, 1 when the command was refused.
    """
    try:
        match arguments.command:
            case "create":
                await _create(operator, " ".join(arguments.name))
            case "issue":
                await _issue(operator, arguments.bot, arguments.label)
            case "list":
                await _list(operator)
            case "match":
                await _match(operator, arguments)
            case "llm":
                await _llm(
                    operator,
                    arguments.action,
                    Settings() if settings is None else settings,
                )
            case _:
                await _revoke(operator, arguments.prefix)
    except DuplicateIdError as error:
        return _refuse(f"{error}; run the command again")
    except ApplicationError as error:
        return _refuse(str(error))
    return 0


def snippets(server_url: str) -> str:
    """Write the snippets an operator copies: the SDK's bot and the MCP registration.

    The token is a placeholder, ``YOUR_BOT_TOKEN``: nothing here reads a token, so
    nothing here can print one.

    :param server_url: The address the bot reaches the server at.
    :return: The text, ending in a newline.
    """
    url = shlex.quote(server_url)
    return (
        f"# 1. A bot with the Python SDK (backgammon-bot).\n"
        f"#    Install it from the repository: uv sync, or in another project\n"
        f"#    uv add --editable /path/to/backgammon_ai/sdk/python\n"
        f"#    Replace {_PLACEHOLDER} with what `{PROGRAM} issue BOT` printed.\n"
        f"export BG_SERVER_URL={url}\n"
        f"export BG_BOT_TOKEN={_PLACEHOLDER}\n"
        f"\n"
        f"# bot.py: run it with `uv run python bot.py`\n"
        f"{_SDK_BOT.replace('__SERVER_URL__', json.dumps(server_url))}\n"
        f"# 2. The MCP server, for Claude Code (backgammon-mcp).\n"
        f"#    Registering a server that runs code and holds a token is the owner's\n"
        f"#    decision, and some organisations need approval first.\n"
        f"#    Run it from the repository, so that `uv run` finds the package.\n"
        f"claude mcp add --env BG_BOT_TOKEN={_PLACEHOLDER} "
        f"--env BG_SERVER_URL={url} backgammon -- uv run backgammon-mcp\n"
    )


async def _on_database(settings: Settings, arguments: argparse.Namespace) -> int:
    """Open the settings' database, run the command, and close it."""
    try:
        operator = build_operator(database=database_for(settings), settings=settings)
    except SettingsError as error:
        return _refuse(str(error))
    try:
        return await execute(operator, arguments, settings)
    except StorageError as error:
        return _refuse(f"{error}; {_STORAGE_HINT}")
    finally:
        await close_operator(operator)


async def _create(operator: Operator, name: str) -> None:
    """Register the bot and say how to issue it a token."""
    bot = await operator.register_bot.execute(name)
    print(f'Created the bot "{bot.display_name}" with id {bot.id}.')
    print(f"Issue it a token with: {PROGRAM} issue {bot.id}")


async def _issue(operator: Operator, bot_id: str, label: str | None) -> None:
    """Issue the token: the secret alone on standard output, the advice beside it."""
    issued = await operator.issue_bot_token.execute(UserId(bot_id), label=label)
    token = issued.token
    named = "" if token.label is None else f' label "{token.label}",'
    print(
        f"Token issued for bot {token.bot_id},{named} prefix {token.prefix}.",
        file=sys.stderr,
        flush=True,
    )
    print(issued.secret, flush=True)
    print(
        "Copy the token above now: it is shown once, and only its SHA-256 hash is "
        "stored.\n"
        f"Revoke it with: {PROGRAM} revoke {token.prefix}",
        file=sys.stderr,
        flush=True,
    )


async def _list(operator: Operator) -> None:
    """Print each bot, and under it its tokens: their prefix, never a secret."""
    entries = await operator.list_bots.execute()
    for entry in entries:
        line = f"{entry.bot.id}  {entry.bot.display_name}"
        if entry.built_in:
            line += "  (built-in: plays inside the server, holds no token)"
        elif not entry.tokens:
            line += "  (no token yet)"
        print(line)
        for token in entry.tokens:
            used = "never" if token.last_used_at is None else _when(token.last_used_at)
            state = (
                "active"
                if token.revoked_at is None
                else f"revoked {_when(token.revoked_at)}"
            )
            print(
                f"    {token.prefix}  {token.label or '-'}  "
                f"created {_when(token.created_at)}  last used {used}  {state}"
            )
    if all(entry.built_in for entry in entries):
        print(
            "No outside bot is registered yet. Register one with: "
            f"{PROGRAM} create NAME"
        )


async def _revoke(operator: Operator, prefix: str) -> None:
    """Revoke the token, and say that the server refuses it from now on."""
    token = await operator.revoke_bot_token.execute(prefix)
    named = "" if token.label is None else f' (label "{token.label}")'
    print(
        f"Revoked {token.prefix}{named} of bot {token.bot_id}: "
        "the server refuses it from now on."
    )


async def _match(operator: Operator, arguments: argparse.Namespace) -> None:
    """Set the match up, then say who plays it and what each bot's operator runs."""
    settings, scoring = _scoring(arguments)
    made = await operator.set_up_bot_match.execute(
        UserId(arguments.white), UserId(arguments.black), settings
    )
    snapshot = made.snapshot
    match_id = snapshot.match_id
    print(
        f"Set up match {match_id}: {_name(snapshot.white)} as White against "
        f"{_name(snapshot.black)} as Black, {scoring}."
    )
    print(
        "Nothing starts until the bots connect: each finds the match in "
        "GET /api/v1/bot/matches and in its decisions. The opening roll decides who "
        "moves first."
    )
    for player in (snapshot.white, snapshot.black):
        print(f"{_name(player)}: {_what_to_run(player, made)}")


async def _llm(operator: Operator, action: str, settings: Settings) -> None:
    """Turn the paid models off or on, show their status, or clean up their records."""
    match action:
        case "off":
            await operator.set_llm_switch.execute(on=True)
            print(
                "The paid models are off: the kill switch is on. Within a few seconds "
                "the server stops offering Claude and ChatGPT, and running matches "
                "fall back to the heuristic bot at their next move.\n"
                f"Turn them back on with: {PROGRAM} llm on"
            )
        case "on":
            await operator.set_llm_switch.execute(on=False)
            print(
                "The paid models are on again: the kill switch is off. They play "
                f"within the daily budget of ${settings.llm_daily_budget_usd:.2f}."
            )
        case "status":
            print(_status(await operator.read_llm_status.execute(), settings))
        case _:
            removed = await operator.clean_up_llm_usage.execute()
            days = settings.llm_usage_retention_days
            print(f"Removed {removed} records of paid calls older than {days} days.")


def _status(status: LlmStatus, settings: Settings) -> str:
    """Say how the switch stands and what the day's calls cost."""
    switch = status.switch
    if switch is None:
        initial = "on" if settings.claude_kill_switch else "off"
        state = (
            "not set: the server goes by BG_CLAUDE_KILL_SWITCH, which is "
            f"{initial} in this environment"
        )
    else:
        word = "on" if switch.value == "true" else "off"
        state = f"{word} (set {_when(switch.updated_at)})"
    lines = [
        f"Kill switch: {state}.",
        f"Spent on {status.day.isoformat()} (UTC): ${status.spent_usd:.4f} of "
        f"${settings.llm_daily_budget_usd:.2f} (BG_LLM_DAILY_BUDGET_USD here).",
    ]
    lines.extend(
        f"    {total.provider} {total.model}: {total.calls} calls, "
        f"${total.cost_usd:.4f}"
        for total in status.totals
    )
    if settings.openai_kill_switch:
        lines.append(
            "ChatGPT: off by BG_OPENAI_KILL_SWITCH in this environment, whatever the "
            "switch above says; Claude is not affected."
        )
    return "\n".join(lines)


def _what_to_run(player: Player, made: OperatorMatch) -> str:
    """Say what the operator of ``player`` does to have it play the match."""
    match_id = made.snapshot.match_id
    if player.user_id not in {outside.user_id for outside in made.outside}:
        return "a built-in bot; it plays inside the server, and nothing is run for it."
    reads = f"it reads {match_id} with GET /api/v1/bot/matches/{match_id}/detail."
    if player in made.tokenless:
        return (
            f"it has no token yet; issue one with: {PROGRAM} issue {player.user_id}, "
            f"then start the bot; {reads}"
        )
    return f"start the bot with its own token; {reads}"


def _name(player: Player) -> str:
    """Name a player as the output does: its name, then its id."""
    return f"{player.display_name} ({player.user_id})"


def _scoring(arguments: argparse.Namespace) -> tuple[MatchSettings, str]:
    """Return the settings the options ask for, and how to say them."""
    if arguments.jacoby:
        return (
            MatchSettings(length=None, crawford=False, jacoby=True),
            "a money session with the Jacoby rule",
        )
    if arguments.money:
        return (
            MatchSettings(length=None, crawford=False, jacoby=False),
            "a money session",
        )
    length = DEFAULT_LENGTH if arguments.length is None else arguments.length
    points = "point" if length == 1 else "points"
    return (
        MatchSettings(length=length, crawford=True, jacoby=False),
        f"to {length} {points}",
    )


def _points(text: str) -> int:
    """Read the length of a match for the parser.

    :raises argparse.ArgumentTypeError: If it is not a whole number from 1 to
        :data:`MAX_MATCH_LENGTH`.
    """
    try:
        length = int(text)
    except ValueError:
        length = 0
    if not 1 <= length <= MAX_MATCH_LENGTH:
        msg = f"a match is played to 1 to {MAX_MATCH_LENGTH} points"
        raise argparse.ArgumentTypeError(msg)
    return length


def _server_url(text: str) -> str:
    """Read the server's address for the parser: an http or https URL with a host.

    :raises argparse.ArgumentTypeError: If it is none.
    """
    parts = urlsplit(text)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        msg = "the server's address must be an http:// or https:// URL"
        raise argparse.ArgumentTypeError(msg)
    return text.rstrip("/")


def _when(moment: datetime) -> str:
    """Write a time as the listing shows it: UTC, to the minute."""
    return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def _refuse(message: str) -> int:
    """Print a refusal on standard error and return the status 1."""
    print(f"{PROGRAM}: {message}", file=sys.stderr)
    return 1
