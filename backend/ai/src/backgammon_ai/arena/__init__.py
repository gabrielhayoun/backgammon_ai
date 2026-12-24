"""The arena: bots against bots, or against a person, offline.

The arena plays single money games without the cube between two seats, through the
same loop as the server's matches: the engine builds each request, a seat decides,
and the decider checks every command. Nothing here needs a server, a process pool or
a network.

- :mod:`~backgammon_ai.arena.registry` names the bots, the extension point for new
  ones; :mod:`~backgammon_ai.arena.seats` adapts policies and agents to the loop.
- :mod:`~backgammon_ai.arena.games` plays one game, or a series of them, with seeded
  dice, in duplicate pairs when asked.
- :mod:`~backgammon_ai.arena.report` sums a series up, with the intervals of
  :mod:`~backgammon_ai.arena.stats`, and writes it as text.
- :mod:`~backgammon_ai.arena.terminal` lets a person play, and
  :mod:`~backgammon_ai.arena.cli` is the ``backgammon-arena`` command.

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
)
from backgammon_ai.arena.registry import (
    HUMAN,
    REGISTRY,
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
    labels,
    summarize,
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
    "CONFIDENCE",
    "HUMAN",
    "MOST_STEPS",
    "REGISTRY",
    "SYMBOLS",
    "AgentBot",
    "AgentSeat",
    "ArenaError",
    "Bot",
    "Console",
    "EndlessGameError",
    "GameRecord",
    "Interval",
    "InvalidSampleError",
    "Narrator",
    "Observer",
    "PlayerQuitError",
    "PolicyBot",
    "PolicySeat",
    "Registry",
    "Seat",
    "Series",
    "Summary",
    "Tally",
    "TerminalSeat",
    "UnknownBotError",
    "board_text",
    "bot_seat",
    "bot_source",
    "dice_roller",
    "dice_source",
    "format_report",
    "labels",
    "main",
    "mean_interval",
    "play_game",
    "play_series",
    "summarize",
    "wilson_interval",
]
