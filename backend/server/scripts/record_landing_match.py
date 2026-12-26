r"""Record the match that the landing page's hero board replays (BG-76).

The hero replays a finished match between two free built-in bots, in the frame format
of ``GET /api/v1/matches/{id}/replay``, so that the page works with no server and looks
the same every time. This script produces that file from the real server, in memory:
the composition root's application over an in-memory database, the arena's own
``POST /api/v1/arena/matches`` through FastAPI's test client, seeded dice, no pace, and
the two bots deciding in-process at a fixed depth, with no time budget, so that a seed
names one match. Nothing here reaches the network or a paid model.

From the repository's root, the committed fixture is recorded with::

    uv run python backend/server/scripts/record_landing_match.py \
        --out frontend/src/features/landing/landing-match.json

The defaults are the committed ones (:data:`DEFAULT_SEED`, TD 2-ply against TD 0-ply,
one point). ``--check`` records again and exits 1 when the file differs, so that a
change of the bots, the engine or the protocol that alters the match is noticed. The
replay carries no analysis (the hero draws no chart), a fixed match id and a fixed
clock, so the file is the same on every run.
"""

import argparse
import json
import sys
import time
import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from http import HTTPStatus
from pathlib import Path
from typing import Final, override

from fastapi.testclient import TestClient

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import Decision, DecisionRequest
from backgammon_ai.policy import Policy, policy_decision
from backgammon_ai.td import ChampionPolicy
from backgammon_server.application import (
    AnalysisPosition,
    BotTokenId,
    CmdId,
    MatchId,
    PositionAnalysis,
    SessionId,
    UserId,
)
from backgammon_server.infrastructure.dice import SeededDiceSource
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.ratings import Ratings
from backgammon_server.infrastructure.settings import DEVELOPMENT_ORIGINS, Settings
from backgammon_server.main import build_application, create_app

DEFAULT_SEED: Final = 2
"""The dice's seed of the committed recording."""

DEFAULT_WHITE: Final = "bot-td-2ply"
"""The bot that plays White in the committed recording: the network, two plies ahead."""

DEFAULT_BLACK: Final = "bot-td-0ply"
"""The bot that plays Black in the committed recording: the network, no look-ahead."""

DEFAULT_LENGTH: Final = 1
"""The committed match's length in points: one game, so that the fixture stays small."""

TOP_K: Final = 4
"""How many plays the 1-ply and 2-ply searches look at: the catalogue's own setting."""

REPLAY_LIMIT: Final = 500
"""The replay endpoint's largest page: a one-point match fits in one."""

WAIT: Final = 600.0
"""Seconds the recording waits for the match to finish: far more than it takes."""

MATCH_ID: Final = "landing-hero"
"""The recorded match's id: fixed, so that the file does not change from run to run."""

PLIES: Final[Mapping[str, int]] = {
    "bot-td-0ply": 0,
    "bot-td-1ply": 1,
    "bot-td-2ply": 2,
}
"""The built-in bots the recording can seat, by their catalogue id, with their depth."""

type Json = dict[str, Json] | list[Json] | str | int | float | bool | None
"""A value of a JSON document."""

ORIGIN: Final = DEVELOPMENT_ORIGINS[0]
"""The page's origin that the app allows to start a match."""

ARENA: Final = "/api/v1/arena/matches"
SESSIONS: Final = "/api/v1/guest-sessions"
MATCHES: Final = "/api/v1/matches"


class RecordingError(Exception):
    """The match could not be recorded."""


class InProcessAgent(Agent):
    """A bot that decides at once, on the event loop, with a policy and no time limit.

    :param policy: The policy that decides.
    """

    def __init__(self, policy: Policy) -> None:
        """Keep the policy."""
        self.policy = policy

    @override
    async def decide(self, request: DecisionRequest) -> Decision:
        """Return the policy's decision."""
        return policy_decision(self.policy, request)


class NoAnalysis:
    """A position analyser that answers nothing: the recording has no analysis."""

    async def analyse(
        self, positions: Sequence[AnalysisPosition]
    ) -> Sequence[PositionAnalysis] | None:
        """Return ``None``, as an analyser that cannot answer does."""
        del positions
        return None


class FixedClock:
    """A clock that always tells the same instant."""

    def now(self) -> datetime:
        """Return 2026-01-01 00:00 UTC."""
        return datetime(2026, 1, 1, tzinfo=UTC)


class SequentialIds:
    """Ids in the order they are asked for, so that a recording needs no luck."""

    def __init__(self) -> None:
        """Start counting."""
        self._count = 0

    def _next(self) -> int:
        self._count += 1
        return self._count

    def new_user_id(self) -> UserId:
        """Return ``guest-1``, ``guest-2``, and so on."""
        return UserId(f"guest-{self._next()}")

    def new_match_id(self) -> MatchId:
        """Return :data:`MATCH_ID` (a recording starts one match)."""
        self._next()
        return MatchId(MATCH_ID)

    def new_bot_token_id(self) -> BotTokenId:
        """Return ``token-1``, ``token-2``, and so on."""
        return BotTokenId(f"token-{self._next()}")

    def new_session_id(self) -> SessionId:
        """Return a session id that nobody needs to guess: nothing is exposed."""
        return SessionId(f"session-{self._next():032d}")

    def new_cmd_id(self) -> CmdId:
        """Return a UUID of version 7 with a counter in it: a command id's shape."""
        value = 0x7 << 76 | 0b10 << 62 | self._next()
        return CmdId(str(uuid.UUID(int=value)))


def agent_for(bot: str) -> Agent:
    """Return the in-process agent of a built-in bot of the recording.

    :param bot: A catalogue id of :data:`PLIES`.
    :raises RecordingError: If the bot is not one the recording can seat.
    """
    plies = PLIES.get(bot)
    if plies is None:
        msg = f"{bot}: not a bot to record; choose one of {', '.join(PLIES)}"
        raise RecordingError(msg)
    return InProcessAgent(ChampionPolicy(plies, top_k=TOP_K))


def record(
    *,
    seed: int = DEFAULT_SEED,
    white: str = DEFAULT_WHITE,
    black: str = DEFAULT_BLACK,
    length: int = DEFAULT_LENGTH,
    agents: Mapping[UserId, Agent] | None = None,
) -> dict[str, Json]:
    """Play an exhibition on the server in memory and return its replay.

    :param seed: The seed of the dice.
    :param white: The catalogue id of White's bot.
    :param black: The catalogue id of Black's bot.
    :param length: The match's length in points.
    :param agents: Who decides for each bot of the catalogue; the TD bots at a fixed
        depth by default (a test passes quicker ones).
    :return: The replay as ``GET /api/v1/matches/{id}/replay`` answers it, parsed.
    :raises RecordingError: If a bot is not one to record, the arena refuses the match,
        or it does not finish in time.
    """
    seated = (
        {UserId(bot): agent_for(bot) for bot in (white, black)}
        if agents is None
        else agents
    )
    application = build_application(
        database=InMemoryDatabase(),
        dice=SeededDiceSource(seed),
        clock=FixedClock(),
        ids=SequentialIds(),
        agents=seated,
        settings=Settings(arena_pace=0),
        analyser=NoAnalysis(),
        ratings=Ratings(),
    )
    app = create_app(
        {"BG_ENV": "development", "BG_COOKIE_SECURE": "false", "BG_ARENA_PACE": "0"},
        application=application,
    )
    body = {
        "white": white,
        "black": black,
        "format": {"type": "match", "length": length},
        "white_difficulty": None,
        "black_difficulty": None,
    }
    headers = {"origin": ORIGIN}
    with TestClient(app) as client:
        signed = client.post(SESSIONS, headers=headers)
        started = client.post(ARENA, json=body, headers=headers)
        if started.status_code != HTTPStatus.CREATED:
            msg = f"the arena refused the match: {started.status_code} {started.text}"
            raise RecordingError(msg)
        match_id = started.json()["match_id"]
        await_end(client, match_id)
        replay = client.get(
            f"{MATCHES}/{match_id}/replay", params={"limit": REPLAY_LIMIT}
        )
        if signed.status_code not in {HTTPStatus.OK, HTTPStatus.CREATED} or (
            replay.status_code != HTTPStatus.OK
        ):
            msg = f"the replay could not be read: {replay.status_code} {replay.text}"
            raise RecordingError(msg)
        recorded: dict[str, Json] = replay.json()
    return recorded


def await_end(client: TestClient, match_id: str) -> None:
    """Poll the arena's list until the exhibition has finished.

    :raises RecordingError: If it has not finished within :data:`WAIT` seconds.
    """
    deadline = time.monotonic() + WAIT
    while time.monotonic() < deadline:
        for line in client.get(ARENA).json()["matches"]:
            if line["match_id"] == match_id and line["status"] == "finished":
                return
        time.sleep(0.05)
    msg = f"the match did not finish within {WAIT:.0f} s"
    raise RecordingError(msg)


def render(replay: Mapping[str, Json]) -> str:
    """Write a replay as compact JSON with one frame to a line, and a final newline.

    :param replay: The replay, parsed.
    :return: The text of the file: stable, and small enough to diff by frame.
    """
    frames = replay["frames"]
    if not isinstance(frames, list):
        msg = "the replay has no list of frames"
        raise RecordingError(msg)
    lines = [json.dumps(frame, separators=(",", ":")) for frame in frames]
    head = {key: value for key, value in replay.items() if key != "frames"}
    start = json.dumps(head, separators=(",", ":"))[:-1]
    return f'{start},"frames":[\n' + ",\n".join(lines) + "\n]}\n"


def parse_arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    """Read the command line."""
    parser = argparse.ArgumentParser(
        description="Record the match of the landing page's hero board."
    )
    parser.add_argument(
        "--out", type=Path, required=True, help="the file to write (or to check)"
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="dice seed")
    parser.add_argument("--white", default=DEFAULT_WHITE, help="White's bot id")
    parser.add_argument("--black", default=DEFAULT_BLACK, help="Black's bot id")
    parser.add_argument(
        "--length", type=int, default=DEFAULT_LENGTH, help="match length in points"
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="record again and exit 1 if --out differs, writing nothing",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Record the match; the exit status is 0, or 1 if ``--check`` finds a change."""
    arguments = parse_arguments(argv)
    try:
        text = render(
            record(
                seed=arguments.seed,
                white=arguments.white,
                black=arguments.black,
                length=arguments.length,
            )
        )
    except RecordingError as error:
        print(f"record_landing_match: {error}", file=sys.stderr)
        return 2
    out: Path = arguments.out
    if arguments.check:
        if out.exists() and out.read_text(encoding="utf-8") == text:
            print(f"{out} is up to date")
            return 0
        print(f"{out} differs from a new recording")
        return 1
    out.write_text(text, encoding="utf-8")
    frames = text.count("\n") - 2
    print(f"wrote {out}: {frames} frames, {len(text.encode())} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
