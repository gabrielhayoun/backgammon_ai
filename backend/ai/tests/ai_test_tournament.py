"""Helpers for the tests of the tournament's judge and report (BG-83).

They record real games between policy bots with the arena's own tape, and put LLM
calls into the steps by hand, so no test needs a model: the judge replays the games
with the engine, and the report reads the calls as written.
"""

import copy
import gzip
import json
import random
from collections.abc import Mapping, Sequence
from pathlib import Path

from backgammon_ai.arena.games import (
    ARENA_SETTINGS,
    bot_source,
    dice_roller,
    dice_source,
    play_game,
)
from backgammon_ai.arena.llm_report import Game
from backgammon_ai.arena.recording import (
    CallCollector,
    CallRecord,
    CorpusRef,
    GameTape,
    RecordWriter,
    settings_to_json,
    strategy_header,
)
from backgammon_ai.arena.seats import PolicySeat
from backgammon_ai.evaluators import HeuristicEvaluator
from backgammon_ai.policies import HeuristicPolicy, RandomPolicy
from backgammon_ai.policy import Policy
from backgammon_ai.search import SearchPolicy
from backgammon_engine import MatchSettings

type Line = dict[str, object]

BEST_FIRST = 500
"""A search filter wide enough to keep every play: the judge's choice."""


def judge_policy(plies: int = 0) -> SearchPolicy:
    """Return the bot that plays what the heuristic judge likes best at ``plies``."""
    return SearchPolicy(HeuristicEvaluator(), plies=plies, top_k=BEST_FIRST)


def random_policy(seed: int) -> Policy:
    """Return a random bot with its own source."""
    return RandomPolicy(bot_source(seed, 1))


def heuristic_policy() -> Policy:
    """Return the heuristic bot."""
    return HeuristicPolicy()


def call(  # noqa: PLR0913 (a call's fields, all keyword-only)
    *,
    model: str = "claude-haiku-5-5",
    latency: float | None = 2.0,
    cost: float | None = 0.01,
    fallback: str | None = None,
    comment: str | None = "A sound play.",
    input_tokens: int = 1000,
    output_tokens: int = 500,
) -> CallRecord:
    """Return one LLM call, as a record holds it."""
    return CallRecord(
        model=model,
        effort="medium",
        latency=latency,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_write_tokens=0,
        cache_read_tokens=100,
        cost_usd=cost,
        spent_usd=None,
        play_id=None if fallback else 0,
        comment=None if fallback else comment,
        fallback=fallback,
    )


def play_lines(  # noqa: PLR0913 (a game's parts, all keyword-only)
    white: Policy,
    black: Policy,
    *,
    seed: int = 1,
    index: int = 0,
    names: tuple[str, str] = ("white-bot", "black-bot"),
    settings: MatchSettings = ARENA_SETTINGS,
    calls_for: Mapping[str, CallRecord] | None = None,
    complete: bool = True,
) -> list[Line]:
    """Play one money game between two policies and return the lines it records.

    :param calls_for: A call to attach to every non-forced play of the named bots, as
        if they were models.
    :param complete: Whether the session ends complete; if not, the last step's game
        is not won (the lines are cut after a few steps).
    """
    sunk: list[list[Line]] = []
    collector = CallCollector()
    tape = GameTape(
        {"index": index, "white": names[0], "black": names[1], "seed": seed},
        collector=collector,
        sink=sunk.append,
        spent=lambda: 1.5,
    )
    play_game(
        PolicySeat(white),
        PolicySeat(black),
        roll=dice_roller(dice_source(seed, index // 2)),
        tape=tape,
        settings=settings,
    )
    tape.finish(complete=True)
    lines = sunk[0]
    if calls_for:
        lines = attach_calls(lines, names, calls_for)
    if not complete:
        steps = [line for line in lines if line["type"] in ("session", "step")][:12]
        lines = [*steps, {"type": "end", "complete": False, "spent_usd": 1.5}]
    return lines


def attach_calls(
    lines: Sequence[Line], names: tuple[str, str], calls_for: Mapping[str, CallRecord]
) -> list[Line]:
    """Return a copy of ``lines`` whose non-forced plays by named bots carry a call."""
    changed = copy.deepcopy(list(lines))
    for line in changed:
        if line["type"] != "step" or line["kind"] != "play" or line["forced"]:
            continue
        bot = names[0] if line["side"] == "white" else names[1]
        if bot in calls_for:
            line["calls"] = [calls_for[bot].to_json()]
    return changed


def write_record(  # noqa: PLR0913 (a record's parts)
    directory: Path,
    stem: str,
    sessions: Sequence[Sequence[Line]],
    *,
    bots: tuple[str, str],
    duplicate: bool = True,
    kind: str = "roundrobin",
    seed: int = 7,
    max_bytes: int = 400_000,
    strategy: str = "none",
    corpus: CorpusRef | None = None,
) -> list[Path]:
    """Write sessions to record files, as the arena's writer does, and return them.

    :param strategy: The strategy the header names, unless it is ``none``.
    :param corpus: The corpus the header names beside it, if any (BG-90).
    """
    writer = RecordWriter(
        directory,
        stem,
        {
            "kind": kind,
            "bots": list(bots),
            "seed": seed,
            "duplicate": duplicate,
            "settings": settings_to_json(ARENA_SETTINGS),
            **strategy_header(strategy, corpus),
        },
        max_bytes=max_bytes,
    )
    for lines in sessions:
        writer.write(list(lines))
    writer.close()
    return writer.paths


def read_gzip_lines(path: Path) -> list[Line]:
    """Read a gzipped JSON Lines file as raw objects."""
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return [json.loads(text) for text in stream]


def seeded(seed: int) -> random.Random:
    """Return a random source, for tests that draw their own."""
    return random.Random(seed)  # noqa: S311 - reproducible tests


def game_of(  # noqa: PLR0913 (a game's facts, all keyword-only)
    white: str,
    black: str,
    winner: str | None,
    *,
    points: int = 1,
    level: str = "single",
    index: int = 0,
    stem: str = "stage/a-vs-b",
    duplicate: bool = True,
    pair: tuple[str, str] | None = None,
    calls: Mapping[str, Sequence[CallRecord]] | None = None,
) -> Game:
    """Build a game by hand; ``winner`` ``None`` makes it an incomplete one.

    :param calls: The calls each bot made in the game, in its first steps.
    """
    game_id = f"{stem}#{index}"
    lines: list[Mapping[str, object]] = [
        {"type": "session", "index": index, "white": white, "black": black}
    ]
    number = 0
    for bot, made in (calls or {}).items():
        for record in made:
            lines.append(
                {
                    "type": "step",
                    "n": number,
                    "side": "white" if bot == white else "black",
                    "kind": "play",
                    "forced": False,
                    "calls": [record.to_json()],
                }
            )
            number += 1
    if winner is not None:
        lines.append(
            {
                "type": "won",
                "game": 0,
                "winner": "white" if winner == white else "black",
                "level": level,
                "points": points,
            }
        )
    lines.append({"type": "end", "complete": winner is not None, "spent_usd": 0.0})
    return Game(
        id=game_id,
        unit=f"{stem}#{index // 2}" if duplicate else game_id,
        pair=pair or (white, black),
        white=white,
        black=black,
        settings=ARENA_SETTINGS,
        complete=winner is not None,
        winner=winner,
        level=level if winner is not None else None,
        points=points if winner is not None else 0,
        lines=tuple(lines),
    )
