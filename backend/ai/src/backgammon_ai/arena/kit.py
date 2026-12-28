"""What a series needs beside its bots: a ledger, a record, a way to stop (BG-82).

A series that seats an LLM bot, or is asked to ``--record``, carries a
:class:`SeriesKit`, the one object the command's loop talks to:

- :meth:`~SeriesKit.instruments` is what the LLM bots are built with: the collector
  that holds each call for its step, and the ledger that charges and stops them;
- :meth:`~SeriesKit.tapes` gives the recording of each game or match, written to one
  file per series, ``FIRST-vs-SECOND-seedN``, when the game ends;
- :meth:`~SeriesKit.more` asks before each game or unit whether the ledger has room;
- :meth:`~SeriesKit.unit_done` tells the ledger what the unit just played cost, and
  :meth:`~SeriesKit.close` saves the spend and closes the record.

:func:`make_ledger` builds the ledger from the options, and :func:`spend_line` writes
what a run spent, for the end of its report. The round-robin does the same per fixture
(:mod:`~backgammon_ai.arena.roundrobin`).
"""

import os
from collections.abc import Iterable, Mapping
from pathlib import Path

from backgammon_ai.arena.games import Tapes
from backgammon_ai.arena.instruments import Instruments
from backgammon_ai.arena.options import Arguments
from backgammon_ai.arena.recording import (
    CallCollector,
    CorpusRef,
    GameTape,
    RecordWriter,
    settings_to_json,
    strategy_header,
)
from backgammon_ai.arena.registry import HUMAN, AgentBot, Registry
from backgammon_ai.arena.spend import DailySpend, SpendLedger, default_ledger_path
from backgammon_engine import MatchSettings

__all__ = ["SeriesKit", "make_ledger", "spend_line", "uses_llm"]


def uses_llm(registry: Registry, names: Iterable[str]) -> bool:
    """Whether any of the named contenders is a bot that makes billed calls."""
    return any(
        isinstance(bot, AgentBot) and bot.instrumented is not None
        for bot in (registry.get(name) for name in names if name != HUMAN)
    )


def make_ledger(
    arguments: Arguments, environ: Mapping[str, str] | None = None
) -> SpendLedger:
    """Build the ledger the options ask for.

    :param arguments: The parsed arguments: ``--max-spend-usd`` and ``--spend-ledger``.
    :param environ: The variables, for the default ledger's folder; the process
        environment by default.
    :raises InvalidConfigurationError: If the daily file cannot be read.
    """
    variables = os.environ if environ is None else environ
    path = (
        Path(arguments.spend_ledger)
        if arguments.spend_ledger is not None
        else default_ledger_path(variables)
    )
    return SpendLedger(arguments.max_spend_usd, daily=DailySpend(path))


def spend_line(ledger: SpendLedger, calls: int) -> str:
    """Write what the run spent, and what the day has spent with it."""
    return (
        f"Spent {ledger.spent_usd:.4f} dollars on {calls:,} LLM "
        f"{'call' if calls == 1 else 'calls'}; with the earlier runs of the day "
        f"{ledger.total_usd:.4f} of the {ledger.limit_usd:g} dollar cap.\n"
    )


class SeriesKit:
    """The ledger, the collector and the record of one series.

    :param names: The two contenders' names, the first seat first.
    :param kind: ``series`` for the header of the record.
    :param seed: The series' seed.
    :param settings: The rules of every game or match.
    :param duplicate: Whether the series is played in duplicate pairs.
    :param ledger: The run's ledger, when an LLM bot plays.
    :param record: The folder to record to, if any.
    :param strategy: The strategy notes the LLM bots read (BG-86); a header names it
        unless it is ``none``.
    :param strategy_corpus: The corpus ``rag`` looks in instead of the packaged notes
        (BG-90); a header names it by label and digest.
    """

    __slots__ = (
        "_billed",
        "_names",
        "_seed",
        "_strategy",
        "_strategy_corpus",
        "collector",
        "ledger",
        "stop_reason",
        "writer",
    )

    def __init__(  # noqa: PLR0913 (a series' parts, all keyword-only)
        self,
        *,
        names: tuple[str, str],
        seed: int,
        settings: MatchSettings,
        duplicate: bool,
        ledger: SpendLedger | None,
        record: Path | None,
        strategy: str = "none",
        strategy_corpus: CorpusRef | None = None,
    ) -> None:
        """Open nothing yet: the record's file opens with its first game."""
        self._names = names
        self._seed = seed
        self._strategy = strategy
        self._strategy_corpus = strategy_corpus
        self.ledger = ledger
        self.collector = CallCollector()
        self.stop_reason: str | None = None
        self._billed = 0.0
        self.writer = (
            None
            if record is None
            else RecordWriter(
                record,
                f"{names[0]}-vs-{names[1]}-seed{seed}",
                {
                    "kind": "series",
                    "bots": list(names),
                    "seed": seed,
                    "duplicate": duplicate,
                    "settings": settings_to_json(settings),
                    **strategy_header(strategy, strategy_corpus),
                },
            )
        )

    def instruments(self) -> Instruments:
        """Return what the LLM bots are built with."""
        return Instruments(
            collector=self.collector,
            ledger=self.ledger,
            strategy=self._strategy,
            strategy_corpus=self._strategy_corpus,
        )

    def tapes(self) -> Tapes | None:
        """Return the tape maker, or ``None`` when nothing is recorded."""
        writer = self.writer
        if writer is None:
            return None
        ledger = self.ledger

        def tape(index: int) -> GameTape:
            first_white = index % 2 == 0
            white, black = self._names if first_white else self._names[::-1]
            return GameTape(
                {"index": index, "white": white, "black": black, "seed": self._seed},
                collector=self.collector,
                sink=writer.write,
                spent=(lambda: None) if ledger is None else (lambda: ledger.spent_usd),
            )

        return tape

    def more(self) -> bool:
        """Whether the next game or unit may start; remembers when it may not."""
        if self.ledger is None or self.ledger.can_start():
            return True
        self.stop_reason = self.ledger.no_room()
        return False

    def unit_done(self) -> None:
        """Tell the ledger what was spent since the last unit finished."""
        cost = self.collector.cost_usd - self._billed
        self._billed = self.collector.cost_usd
        if self.ledger is not None:
            self.ledger.unit_finished(cost)

    def close(self) -> None:
        """Save the run's spend and close its record."""
        if self.writer is not None:
            self.writer.close()
        if self.ledger is not None:
            self.ledger.close()
