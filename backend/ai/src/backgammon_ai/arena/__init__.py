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
- :mod:`~backgammon_ai.arena.recording` writes every game of a run as gzipped JSON Lines
  and replays a record with the engine, and :mod:`~backgammon_ai.arena.spend` counts
  what the LLM bots cost and stops a run at its cap (BG-82); the LLM bots themselves
  are :mod:`~backgammon_ai.arena.llm_bots`, with the ``--env-file`` loader in
  ``envfile`` and the series command's ledger and record in ``kit``, which are the
  commands' own plumbing.
- :mod:`~backgammon_ai.arena.llm_judge` rebuilds each recorded decision with the
  engine and values every legal play with an evaluator (the TD champion), and
  :mod:`~backgammon_ai.arena.llm_report` reads a tournament's records into results,
  costs, latencies and move quality (BG-83); the ``llm-report`` command is
  ``llm_report_cli``. These three are imported by path and not re-exported here.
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
    SpendLimitReachedError,
    UnknownBotError,
)
from backgammon_ai.arena.games import (
    ARENA_SETTINGS,
    MOST_STEPS,
    GameRecord,
    Observer,
    Series,
    Tape,
    Tapes,
    bot_source,
    dice_roller,
    dice_source,
    play_game,
    play_series,
    play_session,
    taped,
)
from backgammon_ai.arena.instruments import Instruments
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
from backgammon_ai.arena.recording import (
    FORMAT,
    MAX_FILE_BYTES,
    CallCollector,
    CallRecord,
    CorpusRef,
    GameTape,
    InvalidRecordError,
    RecordedFile,
    RecordWriter,
    Replay,
    check_session,
    command_from_json,
    command_to_json,
    read_record,
    replay_session,
    settings_from_json,
    settings_to_json,
    strategy_header,
    walk_session,
)
from backgammon_ai.arena.registry import (
    HUMAN,
    LLM_REPORT,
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
    LLM_WORKERS,
    Fixture,
    FixtureResult,
    FixtureStoppedError,
    RoundRobin,
    RoundRobinResult,
    Standing,
    choose_thread_workers,
    choose_workers,
    format_round_robin,
    ordered_results,
    ordered_thread_results,
    pair_seed,
    play_fixture,
    play_round_robin,
    run_fixture,
    schedule,
    standings,
)
from backgammon_ai.arena.seats import AgentSeat, PolicySeat, Seat
from backgammon_ai.arena.spend import DailySpend, SpendLedger, default_ledger_path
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
    "FORMAT",
    "HUMAN",
    "JSON_VERSION",
    "LLM_REPORT",
    "LLM_WORKERS",
    "MAX_FILE_BYTES",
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
    "CallCollector",
    "CallRecord",
    "Console",
    "CorpusRef",
    "DailySpend",
    "EndlessGameError",
    "Fixture",
    "FixtureResult",
    "FixtureStoppedError",
    "GameRecord",
    "GameTape",
    "Instruments",
    "Interval",
    "InvalidMatchLogError",
    "InvalidRecordError",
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
    "RecordWriter",
    "RecordedFile",
    "Registry",
    "Replay",
    "RoundRobin",
    "RoundRobinResult",
    "Seat",
    "Series",
    "SpendLedger",
    "SpendLimitReachedError",
    "Standing",
    "Summary",
    "Tally",
    "Tape",
    "Tapes",
    "TerminalSeat",
    "UnknownBotError",
    "board_text",
    "bot_seat",
    "bot_source",
    "check_session",
    "choose_thread_workers",
    "choose_workers",
    "chunk_seed",
    "command_from_json",
    "command_to_json",
    "default_ledger_path",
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
    "ordered_thread_results",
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
    "read_record",
    "replay_session",
    "rules_text",
    "run_fixture",
    "schedule",
    "settings_from_json",
    "settings_to_json",
    "standings",
    "strategy_header",
    "summarize",
    "summarize_matches",
    "taped",
    "tasks_for",
    "unit_bot_source",
    "unit_means",
    "walk_session",
    "wilson_interval",
]
