"""The arena: bots against bots, or against a person, offline.

The arena plays money games and matches to n points, with or without the cube,
between two seats, through the same loop as the server's matches: the engine builds
each request, a seat decides, and the decider checks every command. By default it
plays single money games without the cube. Nothing here needs a server or a network;
only the round-robin spawns worker processes.

- :mod:`~backgammon_ai.arena.registry` names the bots, the extension point for new
  ones; :mod:`~backgammon_ai.arena.seats` adapts policies and agents to the loop.
- :mod:`~backgammon_ai.arena.games` plays one game, or a series of them, with seeded
  dice, in duplicate pairs when asked, and :func:`play_session` is the loop under
  every kind of play.
- :mod:`~backgammon_ai.arena.matches` plays series of matches to n points, with the
  cube, whose units are independent of each other.
- :mod:`~backgammon_ai.arena.report` sums a series of games up, and
  :mod:`~backgammon_ai.arena.match_report` a series of matches, with the intervals of
  :mod:`~backgammon_ai.arena.stats`, and writes them as text, or as JSON for a
  match log.
- :mod:`~backgammon_ai.arena.roundrobin` plays every pair of several bots over worker
  processes, in a schedule that depends on the seed alone.
- :mod:`~backgammon_ai.arena.match_log` reads a round-robin's JSON log back, and
  :mod:`~backgammon_ai.arena.pubeval` measures bots against PubEval over worker
  processes: the two inputs of the FIBS ratings (:mod:`backgammon_ai.ratings`).
- :mod:`~backgammon_ai.arena.terminal` lets a person play, and
  :mod:`~backgammon_ai.arena.cli` is the ``backgammon-arena`` command, with its
  options in ``options``, the ``roundrobin`` command in ``roundrobin_cli`` and the
  ``ratings`` command in ``ratings_cli``, which are the commands' own plumbing and not
  re-exported here.

Every public name of these modules is importable from here. The package root does not
re-export them: the arena is built on the package, never the other way round.

>>> from backgammon_ai.policies import RandomPolicy
>>> series = Series(games=4, seed=1, duplicate=True)
>>> first, second = (PolicySeat(RandomPolicy(bot_source(1, n))) for n in (1, 2))
>>> summary = summarize(list(play_series(first, second, series)), series)
>>> summary.games, summary.units
(4, 2)
"""

from backgammon_ai.arena.cli import main
from backgammon_ai.arena.errors import (
    ArenaError,
    EndlessGameError,
    InvalidSampleError,
    PlayerQuitError,
    UnknownBotError,
)
from backgammon_ai.arena.games import (
    ARENA_SETTINGS,
    MOST_STEPS,
    GameRecord,
    Observer,
    Series,
    bot_source,
    dice_roller,
    dice_source,
    play_game,
    play_series,
    play_session,
)
from backgammon_ai.arena.match_log import (
    InvalidMatchLogError,
    LoggedMatch,
    LoggedPair,
    MatchLogDocument,
    rated_results,
    read_match_log,
)
from backgammon_ai.arena.match_report import (
    JSON_VERSION,
    MatchLog,
    MatchSummary,
    Pairing,
    PlayedMatch,
    dice_text,
    format_match_report,
    matches_json,
    summarize_matches,
    unit_means,
)
from backgammon_ai.arena.matches import (
    MakeSeats,
    MatchRecord,
    MatchSeries,
    match_dice_source,
    play_matches,
    play_unit,
    unit_bot_source,
)
from backgammon_ai.arena.pubeval import (
    CHUNK_GAMES,
    DEFAULT_GAMES,
    PUBEVAL,
    PubEvalTask,
    chunk_seed,
    measure_pubeval,
    play_task,
    tasks_for,
)
from backgammon_ai.arena.registry import (
    HUMAN,
    RATINGS,
    REGISTRY,
    ROUND_ROBIN,
    AgentBot,
    Bot,
    PolicyBot,
    Registry,
    bot_seat,
)
from backgammon_ai.arena.report import (
    Summary,
    Tally,
    format_report,
    format_table,
    labels,
    rules_text,
    summarize,
)
from backgammon_ai.arena.roundrobin import (
    Fixture,
    RoundRobin,
    RoundRobinResult,
    Standing,
    choose_workers,
    format_round_robin,
    ordered_results,
    pair_seed,
    play_fixture,
    play_round_robin,
    schedule,
    standings,
)
from backgammon_ai.arena.seats import AgentSeat, PolicySeat, Seat
from backgammon_ai.arena.stats import (
    CONFIDENCE,
    Interval,
    mean_interval,
    wilson_interval,
)
from backgammon_ai.arena.terminal import (
    SYMBOLS,
    Console,
    Narrator,
    TerminalSeat,
    board_text,
)

__all__ = [
    "ARENA_SETTINGS",
    "CHUNK_GAMES",
    "CONFIDENCE",
    "DEFAULT_GAMES",
    "HUMAN",
    "JSON_VERSION",
    "MOST_STEPS",
    "PUBEVAL",
    "RATINGS",
    "REGISTRY",
    "ROUND_ROBIN",
    "SYMBOLS",
    "AgentBot",
    "AgentSeat",
    "ArenaError",
    "Bot",
    "Console",
    "EndlessGameError",
    "Fixture",
    "GameRecord",
    "Interval",
    "InvalidMatchLogError",
    "InvalidSampleError",
    "LoggedMatch",
    "LoggedPair",
    "MakeSeats",
    "MatchLog",
    "MatchLogDocument",
    "MatchRecord",
    "MatchSeries",
    "MatchSummary",
    "Narrator",
    "Observer",
    "Pairing",
    "PlayedMatch",
    "PlayerQuitError",
    "PolicyBot",
    "PolicySeat",
    "PubEvalTask",
    "Registry",
    "RoundRobin",
    "RoundRobinResult",
    "Seat",
    "Series",
    "Standing",
    "Summary",
    "Tally",
    "TerminalSeat",
    "UnknownBotError",
    "board_text",
    "bot_seat",
    "bot_source",
    "choose_workers",
    "chunk_seed",
    "dice_roller",
    "dice_source",
    "dice_text",
    "format_match_report",
    "format_report",
    "format_round_robin",
    "format_table",
    "labels",
    "main",
    "match_dice_source",
    "matches_json",
    "mean_interval",
    "measure_pubeval",
    "ordered_results",
    "pair_seed",
    "play_fixture",
    "play_game",
    "play_matches",
    "play_round_robin",
    "play_series",
    "play_session",
    "play_task",
    "play_unit",
    "rated_results",
    "read_match_log",
    "rules_text",
    "schedule",
    "standings",
    "summarize",
    "summarize_matches",
    "tasks_for",
    "unit_bot_source",
    "unit_means",
    "wilson_interval",
]
