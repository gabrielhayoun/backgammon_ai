"""A bot that picks a random legal play: the smallest bot that plays a whole match.

It shows the SDK's three parts: a :class:`~backgammon_bot.Bot` that decides, a
:class:`~backgammon_bot.BotClient` that holds the token, and a
:class:`~backgammon_bot.BotRunner` that plays. It keeps the defaults of the cube: it
    never doubles, takes every double and accepts every resignation.

Get a token from the operator (on your own server: ``backgammon-bots create`` and
``backgammon-bots issue``), then, with the server running::

    export BG_BOT_TOKEN=bgb_...
    uv run python sdk/python/examples/random_bot.py --length 3

``BG_SERVER_URL`` names the server (``http://localhost:8000`` by default).
``--transport poll`` plays over the REST long-poll instead of the bot socket.
"""

import argparse
import asyncio
import os
import random
import sys
from collections.abc import Mapping, Sequence
from typing import Final

from backgammon_bot import (
    Bot,
    BotClient,
    BotDecision,
    BotMatchRequest,
    BotRunner,
    BotSdkError,
    MatchResult,
    MatchToPoints,
    PlayView,
    Transport,
)

DEFAULT_URL: Final = "http://localhost:8000"


class RandomBot(Bot):
    """Plays one of the legal plays, chosen at random.

    :param rng: The source of chance; a new one by default, a seeded one to replay a
        game.
    """

    def __init__(self, rng: random.Random | None = None) -> None:
        """Keep the source of chance."""
        self._rng = random.Random() if rng is None else rng  # noqa: S311 - game play

    async def choose_play(self, decision: BotDecision) -> PlayView:
        """Pick any of the decision's legal plays."""
        return self._rng.choice(decision.plays or ())


async def play(  # noqa: PLR0913 (what a run needs, all keyword-only)
    *,
    url: str,
    token: str,
    transport: str,
    opponent: str,
    length: int,
    matches: int,
    bot: Bot | None = None,
) -> tuple[MatchResult, ...]:
    """Play matches against a built-in bot, and return how each ended.

    :param url: The server's address.
    :param token: The bot's token.
    :param transport: ``socket`` for the bot socket, ``poll`` for the REST long-poll.
    :param opponent: The user id of the built-in bot to play, such as ``bot-random``.
    :param length: The points each match is played to.
    :param matches: How many matches to play, one after the other.
    :param bot: What decides; a :class:`RandomBot` by default.
    """
    async with BotClient(url, token) as client:
        link: Transport = (
            client.socket() if transport == "socket" else client.long_poll()
        )
        runner = BotRunner(RandomBot() if bot is None else bot, client, link)
        request = BotMatchRequest(
            opponent=opponent, format=MatchToPoints(type="match", length=length)
        )
        return await runner.play_matches(request, count=matches)


def main(
    argv: Sequence[str] | None = None, environ: Mapping[str, str] | None = None
) -> int:
    """Play, as the command line asks, and print how each match ended.

    :param argv: The arguments; the process's by default.
    :param environ: The environment; the process's by default.
    :return: The exit status: 0 when the matches were played, 1 when the SDK reports a
        problem (the reason is on standard error), 2 without a token.
    """
    environment = os.environ if environ is None else environ
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--transport", choices=("socket", "poll"), default="socket")
    parser.add_argument("--opponent", default="bot-random", help="a built-in bot's id")
    parser.add_argument("--length", type=int, default=3, help="points to play to")
    parser.add_argument("--matches", type=int, default=1, help="matches to play")
    arguments = parser.parse_args(argv)
    token = environment.get("BG_BOT_TOKEN", "")
    if not token:
        print(
            "random_bot: set BG_BOT_TOKEN to the token the operator issued",
            file=sys.stderr,
        )
        return 2
    try:
        results = asyncio.run(
            play(
                url=environment.get("BG_SERVER_URL", DEFAULT_URL),
                token=token,
                transport=arguments.transport,
                opponent=arguments.opponent,
                length=arguments.length,
                matches=arguments.matches,
            )
        )
    except BotSdkError as problem:
        print(f"random_bot: {problem}", file=sys.stderr)
        return 1
    for result in results:
        verdict = "won" if result.won else "lost"
        print(
            f"match {result.match_id}: {verdict} as {result.side}, "
            f"{result.white_points}-{result.black_points} (white-black)"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
