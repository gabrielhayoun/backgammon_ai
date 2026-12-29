"""The report of a recorded tournament: who won, what it cost and how well they played.

BG-83 compares the LLM models and the TD network from their records alone: every figure
here is read from the gzipped JSON Lines files that ``--record`` wrote
(:mod:`~backgammon_ai.arena.recording`), so the report can be made again, with more
games, whenever a record is added. Nothing is played and no model is asked.

:func:`load_games` reads the files: every session of a money game, with its winner, its
points and its steps. The summaries then answer one question each:

- :func:`bot_results`: each bot's wins and **points per game**, a single game worth 1,
  a gammon 2 and a backgammon 3, with the 95% interval over the independent units: the
  pairs of games that duplicate dice make, whose two games share their dice and so are
  not independent, or the single games;
- :func:`pair_results`: the same for each pair, from the first-named bot's side;
- :func:`cost_results`: calls, fallbacks, tokens, dollars and latency of each bot that
  asked a model, read from the calls the steps carry;
- :func:`quality_results`: the judge's view of each bot's plays
  (:mod:`~backgammon_ai.arena.llm_judge`): the **equity lost** against the best play,
  the blunders and the plays equal to the judge's own;
- :func:`rating_log`: the games as a log of 1-point matches that
  ``backgammon-arena ratings`` can rate by the FIBS formula;
- :func:`compare_strategies` (BG-86): a bot that read strategy notes against the same
  bot without them, over the same opponent and the same dice.

A record whose header names a strategy (``rag`` or ``primer``) is read with its
model bots labelled ``MODEL [STRATEGY]``, so the report lists a bot with and without
notes side by side, as two bots.

:func:`build_report` gathers them, and :func:`format_markdown` and :func:`report_json`
write them for the page and for other programs.
"""

import json
import math
import re
import statistics
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from backgammon_ai.arena.games import GameRecord
from backgammon_ai.arena.llm_judge import (
    Judgement,
    JudgementCache,
    Valuer,
    judge_session,
)
from backgammon_ai.arena.match_report import (
    MatchLog,
    Pairing,
    PlayedMatch,
    matches_json,
)
from backgammon_ai.arena.matches import MatchRecord
from backgammon_ai.arena.recording import CallRecord, InvalidRecordError, read_record
from backgammon_ai.arena.stats import Interval, mean_interval, wilson_interval
from backgammon_engine import MatchSettings, Side, WinLevel

__all__ = [
    "BLUNDER",
    "BotResult",
    "CostResult",
    "Game",
    "Mistake",
    "PairResult",
    "QualityComparison",
    "QualityResult",
    "StrategyComparison",
    "TournamentReport",
    "bot_names",
    "bot_results",
    "build_report",
    "common_results",
    "compare_strategies",
    "cost_results",
    "format_markdown",
    "judge_games",
    "load_games",
    "pair_results",
    "quality_results",
    "rating_log",
    "record_files",
    "report_json",
]

BLUNDER: Final = 0.08
"""A play that gives away more equity than this is a blunder, as GNU Backgammon counts
them: eighty millipoints."""

_PART: Final = re.compile(r"-\d{3}\.jsonl\.gz$")
"""The numbered end of a record file's name."""

_FEWEST_UNITS: Final = 2
"""A mean's interval needs two units at least."""

_TWO: Final = 2
"""A record file holds the games of two bots."""

_NO_STRATEGY: Final = "none"
"""The strategy of a record whose header names none."""

_VARIANT: Final = re.compile(r"(?P<bot>.+) \[(?P<strategy>[^\]]+)\]")
"""A bot label with a strategy: ``claude-haiku-5-5 [rag]``."""

_Z95: Final = statistics.NormalDist().inv_cdf(0.975)
"""The normal quantile of a 95% interval."""

_HIT: Final = "*"
"""The mark of a hit in a play's notation."""

_COMMON_GAMES: Final = 10
"""A benchmark is common to the models when each met it in this many complete games."""

_MILLI: Final = 1000
"""Equity is reported in millipoints, thousandths of a point."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Game:
    """One recorded game of a tournament.

    :param id: Its name: the file's stem with its folder, and the game's index.
    :param unit: The independent unit it belongs to: itself, or with duplicate dice the
        pair it is half of.
    :param pair: The two bots of its file, the first-named first.
    :param white: The bot that played White.
    :param black: The bot that played Black.
    :param settings: The rules the game was played under.
    :param complete: Whether the game was played to its end; a game the spend guard or
        an interruption stopped is not.
    :param winner: The bot that won, for a complete game.
    :param level: How it was won (``single``, ``gammon`` or ``backgammon``).
    :param points: The points it was worth.
    :param lines: The session's lines, as recorded.
    :param strategy: The strategy notes the model bots read (``none``, ``rag`` or
        ``primer``): the record's header names it, and a game of a strategy run has its
        model bots labelled ``MODEL [STRATEGY]`` (BG-86).
    :param slot: Which unit of its pair of bots it belongs to: the same slot of two runs
        of the same seed holds the same dice.
    """

    id: str
    unit: str
    pair: tuple[str, str]
    white: str
    black: str
    settings: MatchSettings
    complete: bool
    winner: str | None
    level: str | None
    points: int
    lines: tuple[Mapping[str, object], ...]
    strategy: str = "none"
    slot: int = 0

    def points_for(self, bot: str) -> int:
        """Return the points ``bot`` won, or minus those it lost; 0 if incomplete."""
        if self.winner is None:
            return 0
        return self.points if self.winner == bot else -self.points

    def calls(self) -> Iterator[tuple[str, CallRecord]]:
        """Yield each LLM call of the game with the bot that made it, in order."""
        for line in self.lines:
            if line["type"] != "step":
                continue
            bot = self.white if line.get("side") == "white" else self.black
            calls = line.get("calls")
            if not isinstance(calls, list):
                msg = "a step of the record holds no list of calls"
                raise InvalidRecordError(msg)
            for call in calls:
                yield bot, CallRecord.from_json(call)


def record_files(paths: Sequence[Path]) -> list[Path]:
    """Return the record files of ``paths``, in the order the paths are given.

    A file stands for itself; a folder for its ``.jsonl.gz`` files, found at any depth
    and sorted by path.
    """
    files: list[Path] = []
    for path in paths:
        files += sorted(path.rglob("*.jsonl.gz")) if path.is_dir() else [path]
    return files


def load_games(paths: Sequence[Path]) -> tuple[Game, ...]:
    """Read every game of the record files and folders in ``paths``.

    :param paths: Record files, and folders that hold them.
    :return: The games, in file order and, within a file, in the order recorded.
    :raises InvalidRecordError: If a file is not a record, holds matches and not money
        games, or a complete game has no winner.
    """
    games: list[Game] = []
    for path in record_files(paths):
        record = read_record(path)
        if record.settings.length is not None:
            msg = f"the record {path} is of matches: the report reads money games"
            raise InvalidRecordError(msg)
        games += _games(path, record.header, record.sessions(), record.settings)
    return tuple(games)


def _games(
    path: Path,
    header: Mapping[str, object],
    sessions: Iterable[tuple[Mapping[str, object], tuple[Mapping[str, object], ...]]],
    settings: MatchSettings,
) -> Iterator[Game]:
    """Yield the games of one record file."""
    stem = f"{path.parent.name}/{_PART.sub('', path.name)}"
    duplicate = header.get("duplicate") is True
    bots = header.get("bots")
    if not isinstance(bots, list) or len(bots) != _TWO:
        msg = f"the record {path} does not name its two bots"
        raise InvalidRecordError(msg)
    strategy = _strategy(path, header)
    held = list(sessions)
    labels = (
        {}
        if strategy == _NO_STRATEGY
        else {name: f"{name} [{strategy}]" for name in _callers(held)}
    )
    pair = (
        labels.get(str(bots[0]), str(bots[0])),
        labels.get(str(bots[1]), str(bots[1])),
    )
    for session, lines in held:
        index = _whole(session, "index")
        white = labels.get(str(session["white"]), str(session["white"]))
        black = labels.get(str(session["black"]), str(session["black"]))
        won = [line for line in lines if line["type"] == "won"]
        complete = lines[-1].get("complete") is True
        if complete and not won:
            msg = f"a complete session of {path} has no won line"
            raise InvalidRecordError(msg)
        game_id = f"{stem}#{index}"
        winner = level = None
        points = 0
        if complete:
            winner = white if won[0]["winner"] == "white" else black
            level, points = str(won[0]["level"]), _whole(won[0], "points")
        yield Game(
            id=game_id,
            unit=f"{stem}#{index // 2}" if duplicate else game_id,
            pair=pair,
            white=white,
            black=black,
            settings=settings,
            complete=complete,
            winner=winner,
            level=level,
            points=points,
            lines=lines,
            strategy=strategy,
            slot=index // 2 if duplicate else index,
        )


def _strategy(path: Path, header: Mapping[str, object]) -> str:
    """Return the strategy a record's header names; ``none`` when it names none.

    A run whose ``rag`` read another corpus than the packaged notes (BG-90) is
    ``rag:LABEL``, so that it stays apart from a run that read the notes.
    """
    strategy = header.get("strategy", _NO_STRATEGY)
    if not isinstance(strategy, str):
        msg = f"the record {path} names a strategy that is not a text"
        raise InvalidRecordError(msg)
    corpus = header.get("strategy_corpus")
    if corpus is None:
        return strategy
    label = corpus.get("label") if isinstance(corpus, Mapping) else None
    if not isinstance(label, str):
        msg = f"the record {path} names a strategy corpus without a label"
        raise InvalidRecordError(msg)
    return f"{strategy}:{label}"


def _callers(
    sessions: Iterable[tuple[Mapping[str, object], tuple[Mapping[str, object], ...]]],
) -> set[str]:
    """Return the bots that made a call to a model in any of the sessions."""
    callers: set[str] = set()
    for session, lines in sessions:
        for line in lines:
            if line["type"] == "step" and line.get("calls"):
                callers.add(
                    str(session["white" if line.get("side") == "white" else "black"])
                )
    return callers


def _whole(line: Mapping[str, object], key: str) -> int:
    """Return a whole-number field of a line, or refuse the record."""
    value = line.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        msg = f"a line of the record holds no whole number {key}"
        raise InvalidRecordError(msg)
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class BotResult:
    """One bot's results over every game it played.

    :param bot: The bot's name.
    :param games: The complete games it played.
    :param wins: The games it won.
    :param win_interval: The Wilson interval of its win rate, at 95%.
    :param points: The points it won less the points it lost.
    :param points_per_game: That, over the games.
    :param points_interval: The 95% interval of points per game, over the independent
        units; ``None`` with fewer than two.
    :param units: How many independent units the interval is over.
    """

    bot: str
    games: int
    wins: int
    win_interval: Interval
    points: int
    points_per_game: float
    points_interval: Interval | None
    units: int

    @property
    def win_rate(self) -> float:
        """The share of its games it won."""
        return self.wins / self.games


@dataclass(frozen=True, slots=True, kw_only=True)
class PairResult:
    """One pair's results, from the first-named bot's side.

    :param first: The first-named bot.
    :param second: The other bot.
    :param result: The first bot's results against the second.
    """

    first: str
    second: str
    result: BotResult


def _result(bot: str, games: Sequence[Game]) -> BotResult:
    """Sum up the results of ``bot`` over ``games``, which it all played."""
    wins = sum(game.winner == bot for game in games)
    by_unit: dict[str, list[int]] = defaultdict(list)
    for game in games:
        by_unit[game.unit].append(game.points_for(bot))
    means = [statistics.fmean(values) for values in by_unit.values()]
    points = sum(game.points_for(bot) for game in games)
    return BotResult(
        bot=bot,
        games=len(games),
        wins=wins,
        win_interval=wilson_interval(wins, len(games)),
        points=points,
        points_per_game=points / len(games),
        points_interval=mean_interval(means) if len(means) >= _FEWEST_UNITS else None,
        units=len(means),
    )


def _played(games: Iterable[Game]) -> list[Game]:
    """Keep the complete games: the others are not in any result."""
    return [game for game in games if game.complete]


def bot_names(games: Iterable[Game]) -> tuple[str, ...]:
    """Return the bots of ``games``, in the order they first appear."""
    names = (name for game in games for name in game.pair)
    return tuple(dict.fromkeys(names))


def bot_results(games: Iterable[Game]) -> tuple[BotResult, ...]:
    """Return each bot's results over all its complete games, best points first.

    A bot is compared with others only through the opponents it met: read these with
    :func:`pair_results`, which fixes the opponent.

    :param games: The tournament's games.
    """
    played = _played(games)
    results = [
        _result(bot, mine)
        for bot in bot_names(played)
        if (mine := [game for game in played if bot in game.pair])
    ]
    return tuple(sorted(results, key=lambda result: -result.points_per_game))


def pair_results(games: Iterable[Game]) -> tuple[PairResult, ...]:
    """Return the results of each pair of bots, in the order the pairs first appear.

    A pair met in several files is one pair, whichever bot was named first the first
    time.

    :param games: The tournament's games.
    """
    played = _played(games)
    firsts: dict[frozenset[str], tuple[str, str]] = {}
    for game in played:
        firsts.setdefault(frozenset(game.pair), game.pair)
    return tuple(
        PairResult(
            first=first,
            second=second,
            result=_result(
                first, [game for game in played if frozenset(game.pair) == key]
            ),
        )
        for key, (first, second) in firsts.items()
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class CostResult:
    """What a bot's calls to a model cost, and how long they took.

    :param bot: The bot's name.
    :param games: The complete games it played.
    :param calls: Its calls, in every session recorded, stopped ones included.
    :param fallbacks: The calls whose play did not stand: the heuristic bot played.
    :param cost_usd: What the calls cost, in US dollars.
    :param game_cost_usd: What the calls of its complete games cost.
    :param wins: The games it won.
    :param input_tokens: Input tokens read in full, with the cache's.
    :param output_tokens: Output tokens, thinking included.
    :param cache_tokens: Input tokens written to the cache and read from it.
    :param latency_mean: The mean seconds a call took; ``None`` with no timed call.
    :param latency_median: Their median.
    :param latency_p90: Their 90th percentile, by the nearest rank.
    """

    bot: str
    games: int
    calls: int
    fallbacks: int
    cost_usd: float
    game_cost_usd: float
    wins: int
    input_tokens: int
    output_tokens: int
    cache_tokens: int
    latency_mean: float | None
    latency_median: float | None
    latency_p90: float | None

    @property
    def cost_per_game(self) -> float:
        """The dollars a complete game cost this bot, on average."""
        return self.game_cost_usd / self.games

    @property
    def cost_per_win(self) -> float | None:
        """The dollars its complete games cost for each game won; ``None`` if none."""
        return self.game_cost_usd / self.wins if self.wins else None

    @property
    def calls_per_game(self) -> float:
        """The calls it made in each complete game, on average."""
        return self.calls / self.games

    @property
    def fallback_rate(self) -> float:
        """The share of its calls whose play did not stand."""
        return self.fallbacks / self.calls

    @property
    def output_per_call(self) -> float:
        """The output tokens a call produced on average, thinking included."""
        return self.output_tokens / self.calls


def cost_results(games: Iterable[Game]) -> tuple[CostResult, ...]:
    """Return the cost of each bot that asked a model, in the order they appear.

    Every call counts toward the total, even in a game that was stopped; the per-game
    figures count complete games alone.

    :param games: The tournament's games.
    """
    everything = list(games)
    calls: dict[str, list[CallRecord]] = defaultdict(list)
    in_games: dict[str, list[CallRecord]] = defaultdict(list)
    for game in everything:
        for bot, call in game.calls():
            calls[bot].append(call)
            if game.complete:
                in_games[bot].append(call)
    played = _played(everything)
    return tuple(
        _cost(
            bot,
            calls[bot],
            in_games[bot],
            [game for game in played if bot in (game.white, game.black)],
        )
        for bot in bot_names(everything)
        if bot in calls
    )


def _cost(
    bot: str,
    calls: Sequence[CallRecord],
    in_games: Sequence[CallRecord],
    played: Sequence[Game],
) -> CostResult:
    """Sum up the calls of one bot."""
    times = sorted(call.latency for call in calls if call.latency is not None)
    return CostResult(
        bot=bot,
        games=len(played),
        calls=len(calls),
        fallbacks=sum(call.fallback is not None for call in calls),
        cost_usd=sum(call.cost_usd or 0.0 for call in calls),
        game_cost_usd=sum(call.cost_usd or 0.0 for call in in_games),
        wins=sum(game.winner == bot for game in played),
        input_tokens=sum(call.input_tokens for call in calls),
        output_tokens=sum(call.output_tokens for call in calls),
        cache_tokens=sum(
            call.cache_write_tokens + call.cache_read_tokens for call in calls
        ),
        latency_mean=statistics.fmean(times) if times else None,
        latency_median=statistics.median(times) if times else None,
        latency_p90=times[max(0, math.ceil(0.9 * len(times)) - 1)] if times else None,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class QualityResult:
    """How well a bot's plays compare with the judge's, over its judged decisions.

    :param bot: The bot's name.
    :param decisions: The decisions in which it had a choice.
    :param fallbacks: Those whose play came from the fallback bot, not the model.
    :param judged: The decisions the figures below are over: the plays the bot made.
    :param mean_loss: The mean equity given away, in points.
    :param loss_interval: Its 95% interval, over the games, since the decisions of a
        game are not independent; ``None`` with fewer than two games.
    :param blunders: The judged plays that gave away more than :data:`BLUNDER`.
    :param best: The judged plays as good as the judge's best.
    :param hits: The judged plays that hit a blot.
    :param judge_hits: The judged decisions in which the judge's best play hits one.
    :param loss_se: The standard error of the mean loss, over the games; ``None`` with
        fewer than two games. The interval is it times the normal quantile, cut at zero.
    """

    bot: str
    decisions: int
    fallbacks: int
    judged: int
    mean_loss: float
    loss_interval: Interval | None
    blunders: int
    best: int
    hits: int
    judge_hits: int
    loss_se: float | None = None

    @property
    def hit_rate(self) -> float:
        """The share of the judged plays that hit."""
        return self.hits / self.judged

    @property
    def judge_hit_rate(self) -> float:
        """The share of the judged decisions in which the judge's best play hits."""
        return self.judge_hits / self.judged

    @property
    def blunder_rate(self) -> float:
        """The share of the judged plays that were blunders."""
        return self.blunders / self.judged

    @property
    def best_rate(self) -> float:
        """The share of the judged plays equal to the judge's best."""
        return self.best / self.judged

    @property
    def fallback_rate(self) -> float:
        """The share of the decisions the fallback bot played."""
        return self.fallbacks / self.decisions


def quality_results(judgements: Iterable[Judgement]) -> tuple[QualityResult, ...]:
    """Return each judged bot's play quality, best (least equity lost) first.

    A decision the fallback bot played is counted but not judged: the model did not
    choose it. The interval of the mean loss treats the games as the independent
    units, with the ratio estimator's variance.

    :param judgements: The judged decisions.
    """
    by_bot: dict[str, list[Judgement]] = defaultdict(list)
    for judgement in judgements:
        by_bot[judgement.bot].append(judgement)
    results = [_quality(bot, items) for bot, items in by_bot.items()]
    return tuple(
        sorted(
            (result for result in results if result.judged),
            key=lambda result: result.mean_loss,
        )
    )


def _quality(bot: str, items: Sequence[Judgement]) -> QualityResult:
    """Sum up the decisions of one bot."""
    stood = [item for item in items if not item.fallback]
    per_game: dict[str, list[float]] = defaultdict(list)
    for item in stood:
        per_game[item.game].append(item.loss)
    return QualityResult(
        bot=bot,
        decisions=len(items),
        fallbacks=len(items) - len(stood),
        judged=len(stood),
        mean_loss=statistics.fmean(item.loss for item in stood) if stood else 0.0,
        loss_interval=_ratio_interval(list(per_game.values())),
        loss_se=_ratio_error(list(per_game.values())),
        blunders=sum(item.loss > BLUNDER for item in stood),
        best=sum(item.is_best for item in stood),
        hits=sum(_HIT in item.chosen for item in stood),
        judge_hits=sum(_HIT in item.valuation.best for item in stood),
    )


def _ratio_error(groups: Sequence[Sequence[float]]) -> float | None:
    """Return the standard error of the mean over all values, the groups being clusters.

    The mean is total over count; its variance is the clusters' residuals around it,
    summed, over the count squared, with the usual small-sample factor. ``None`` with
    fewer than two clusters.
    """
    if len(groups) < _FEWEST_UNITS:
        return None
    count = sum(len(group) for group in groups)
    mean = sum(sum(group) for group in groups) / count
    residuals = sum((sum(group) - mean * len(group)) ** 2 for group in groups)
    clusters = len(groups)
    return math.sqrt(clusters / (clusters - 1) * residuals / count**2)


def _ratio_interval(groups: Sequence[Sequence[float]]) -> Interval | None:
    """Return the 95% interval of that mean, cut at zero: ``None`` with one cluster."""
    error = _ratio_error(groups)
    if error is None:
        return None
    count = sum(len(group) for group in groups)
    mean = sum(sum(group) for group in groups) / count
    margin = _Z95 * error
    return Interval(low=max(0.0, mean - margin), high=mean + margin)


def rating_log(games: Iterable[Game]) -> str:
    """Write the complete games as a match log of 1-point matches, for the ratings.

    ``backgammon-arena ratings`` rates matches to n points, and a money game has no
    length, so each game is a 1-point match, won by whoever won the game: the FIBS
    formula then rates the bots by their wins and losses alone, in the order the games
    are listed (file order).

    :param games: The tournament's games.
    :return: The JSON document ``backgammon-arena ratings`` reads.
    """
    played = _played(games)
    pairings: dict[frozenset[str], Pairing] = {}
    for game in played:
        pairings.setdefault(
            frozenset(game.pair),
            Pairing(first=game.pair[0], second=game.pair[1], seed=len(pairings)),
        )
    counts: dict[frozenset[str], int] = defaultdict(int)
    matches: list[PlayedMatch] = []
    for game in played:
        key = frozenset(game.pair)
        pairing = pairings[key]
        first_side = Side.WHITE if game.white == pairing.first else Side.BLACK
        winner = Side.WHITE if game.winner == game.white else Side.BLACK
        first_won = game.winner == pairing.first
        single = GameRecord(
            index=0,
            first=first_side,
            winner=winner,
            level=WinLevel(game.level),
            points=game.points,
        )
        record = MatchRecord(
            index=counts[key],
            first=first_side,
            winner=winner,
            first_score=game.points if first_won else 0,
            second_score=0 if first_won else game.points,
            games=(single,),
        )
        matches.append(
            PlayedMatch(
                order=len(matches),
                first=pairing.first,
                second=pairing.second,
                record=record,
            )
        )
        counts[key] += 1
    log = MatchLog(
        seed=0,
        settings=MatchSettings(length=1, crawford=True, jacoby=False, max_cube=1),
        duplicate=any(game.unit != game.id for game in played),
        matches=max(counts.values(), default=0),
        pairings=tuple(pairings.values()),
        played=tuple(matches),
    )
    return matches_json(log)


def judge_games(
    games: Iterable[Game],
    judge: Valuer,
    *,
    cache: JudgementCache | None = None,
    sample: int = 1,
    after_game: Callable[[int], None] | None = None,
) -> list[Judgement]:
    """Judge every decision with a choice in the complete games.

    :param games: The tournament's games; a stopped one is skipped.
    :param judge: Values the plays.
    :param cache: Earlier valuations, read first and added to.
    :param sample: Judge one decision in this many (see
        :func:`~backgammon_ai.arena.llm_judge.judge_session`).
    :param after_game: Called with the number of games gone through, after each, for
        progress.
    :return: The judgements, in game order.
    """
    judgements: list[Judgement] = []
    for number, game in enumerate(games, start=1):
        if game.complete:
            judgements += judge_session(
                game.id,
                game.settings,
                game.lines,
                judge,
                white=game.white,
                black=game.black,
                cache=cache,
                sample=sample,
            )
        if after_game is not None:
            after_game(number)
    return judgements


@dataclass(frozen=True, slots=True, kw_only=True)
class QualityComparison:
    """A bot's play quality beside its baseline's, as the judge measured both (BG-86).

    :param loss: The bot's mean equity lost per judged play, in points.
    :param baseline_loss: The baseline's.
    :param difference: The bot's mean loss less the baseline's: below zero is better.
    :param interval: Its 95% interval from the two standard errors, which are over
        different games; ``None`` when either has none.
    :param blunder_rate: The share of the bot's judged plays that were blunders.
    :param baseline_blunder_rate: The baseline's.
    :param hit_rate: The share of the bot's judged plays that hit.
    :param baseline_hit_rate: The baseline's.
    :param judge_hit_rate: The share of the bot's judged decisions in which the judge's
        best play hits.
    """

    loss: float
    baseline_loss: float
    difference: float
    interval: Interval | None
    blunder_rate: float
    baseline_blunder_rate: float
    hit_rate: float
    baseline_hit_rate: float
    judge_hit_rate: float


@dataclass(frozen=True, slots=True, kw_only=True)
class StrategyComparison:
    """A bot that read strategy notes, against the same bot without them (BG-86).

    Both played the same opponent from the same seed, so the same slot of the two runs
    holds the same dice; the points are compared over the slots both completed.

    :param bot: The bot with the strategy, labelled ``MODEL [STRATEGY]``.
    :param baseline: The same model without it.
    :param strategy: The strategy.
    :param opponent: The opponent both played.
    :param units: The slots, of one game or of a duplicate pair, that both completed.
    :param points: The bot's points per game over those slots.
    :param baseline_points: The baseline's, over the same slots.
    :param difference: The mean over the slots of the bot's points less the baseline's.
    :param interval: Its 95% interval over the slots; ``None`` with fewer than two.
    :param quality: The judge's view of the two bots' plays (all the plays each
        judged); ``None`` unless the judge ran on both.
    """

    bot: str
    baseline: str
    strategy: str
    opponent: str
    units: int
    points: float
    baseline_points: float
    difference: float
    interval: Interval | None
    quality: QualityComparison | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Mistake:
    """One play that gave away a lot of equity, with what the model said of it.

    :param bot: The bot that made it.
    :param game: The game it was made in.
    :param step: The step's number in the game.
    :param loss: The equity given away.
    :param chosen: The play made, in notation.
    :param best: The judge's best play.
    :param comment: The model's comment on its play.
    """

    bot: str
    game: str
    step: int
    loss: float
    chosen: str
    best: str
    comment: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class TournamentReport:
    """Everything the report holds.

    :param games: The games read, complete or not.
    :param bots: Each bot's results over all its games.
    :param pairs: Each pair's results.
    :param costs: What each model's calls cost.
    :param quality: The judge's view of each bot, if a judge ran.
    :param mistakes: The largest mistakes of each bot that asked a model.
    :param judge: What the judge was, as a sentence; empty if none ran.
    :param common_benchmarks: The benchmarks every model met in enough games to be
        compared on: the opponents that make the models' points per game comparable.
    :param common: Each model's results against those benchmarks pooled, best
        first; empty unless there are at least two such benchmarks.
    :param comparisons: Each bot that read strategy notes against the same bot without
        them (BG-86); empty when no record names a strategy.
    """

    games: tuple[Game, ...]
    bots: tuple[BotResult, ...]
    pairs: tuple[PairResult, ...]
    costs: tuple[CostResult, ...]
    quality: tuple[QualityResult, ...]
    mistakes: tuple[Mistake, ...]
    judge: str
    common_benchmarks: tuple[str, ...] = ()
    common: tuple[BotResult, ...] = ()
    comparisons: tuple[StrategyComparison, ...] = ()

    @property
    def total_cost(self) -> float:
        """What every recorded call cost, in US dollars."""
        return sum(cost.cost_usd for cost in self.costs)

    @property
    def models(self) -> tuple[str, ...]:
        """The bots that asked a model, in the order they appear."""
        return tuple(cost.bot for cost in self.costs)


def common_results(
    games: Iterable[Game], models: Sequence[str], benchmarks: Sequence[str]
) -> tuple[tuple[str, ...], tuple[BotResult, ...]]:
    """Pool each model's games against the benchmarks every model met enough.

    Models face different opponents, in different numbers, so their pooled points per
    game across all opponents cannot be compared; against the same opponents they can.

    :param games: The tournament's games.
    :param models: The bots that asked a model.
    :param benchmarks: The bots that asked none.
    :return: The benchmarks every model met in at least ten complete games, and each
        model's results against them pooled, best first; both empty unless there are at
        least two such benchmarks.
    """
    played = _played(games)

    def met(model: str, benchmark: str) -> list[Game]:
        return [game for game in played if set(game.pair) == {model, benchmark}]

    common = tuple(
        benchmark
        for benchmark in benchmarks
        if all(len(met(model, benchmark)) >= _COMMON_GAMES for model in models)
    )
    if len(common) < _FEWEST_UNITS or not models:
        return (), ()
    results = [
        _result(model, [game for bench in common for game in met(model, bench)])
        for model in models
    ]
    return common, tuple(sorted(results, key=lambda result: -result.points_per_game))


def compare_strategies(
    games: Iterable[Game], quality: Iterable[QualityResult] = ()
) -> tuple[StrategyComparison, ...]:
    """Compare each bot labelled with a strategy with the same bot without one.

    For each such bot and each opponent that both it and its baseline met, the
    points per game over the slots both completed, as a paired difference, and, when
    the judge ran, the difference of the two bots' equity lost per play (all the plays
    each judged), blunder and hit rates.

    :param games: The games, from :func:`load_games`, of both runs.
    :param quality: Each bot's play quality, from :func:`quality_results`.
    :return: One comparison for each bot and opponent, in the order the bots appear.
    """
    played = _played(games)
    judged = {item.bot: item for item in quality}
    names = bot_names(played)
    comparisons: list[StrategyComparison] = []
    for label in names:
        variant = _VARIANT.fullmatch(label)
        if variant is None:
            continue
        opponents = dict.fromkeys(
            other
            for game in played
            if label in game.pair
            for other in game.pair
            if other != label
        )
        for baseline in _baselines(variant["bot"], variant["strategy"], names):
            for opponent in opponents:
                comparison = _compare(played, label, baseline, opponent, judged)
                if comparison is not None:
                    comparisons.append(comparison)
    return tuple(comparisons)


def _baselines(bot: str, strategy: str, names: Iterable[str]) -> list[str]:
    """Return what a strategy bot is compared with.

    The model without notes and, for ``rag`` over another corpus (BG-90), the same model
    with the packaged notes, when its run is among the games.
    """
    baselines = [bot]
    word, _, corpus = strategy.partition(":")
    notes = f"{bot} [{word}]"
    if corpus and notes in names:
        baselines.append(notes)
    return baselines


def _compare(
    played: Sequence[Game],
    label: str,
    baseline: str,
    opponent: str,
    judged: Mapping[str, QualityResult],
) -> StrategyComparison | None:
    """Compare one strategy bot with one baseline over the dice both completed."""
    mine = _slots(played, label, opponent)
    theirs = _slots(played, baseline, opponent)
    shared = sorted(mine.keys() & theirs.keys())
    variant = _VARIANT.fullmatch(label)
    if not shared or variant is None:
        return None
    differences = [mine[slot] - theirs[slot] for slot in shared]
    return StrategyComparison(
        bot=label,
        baseline=baseline,
        strategy=variant["strategy"],
        opponent=opponent,
        units=len(shared),
        points=statistics.fmean(mine[slot] for slot in shared),
        baseline_points=statistics.fmean(theirs[slot] for slot in shared),
        difference=statistics.fmean(differences),
        interval=(
            mean_interval(differences) if len(differences) >= _FEWEST_UNITS else None
        ),
        quality=_quality_difference(judged.get(label), judged.get(baseline)),
    )


def _slots(games: Sequence[Game], bot: str, opponent: str) -> dict[int, float]:
    """Return ``bot``'s points per game against ``opponent``, by slot."""
    by_slot: dict[int, list[int]] = defaultdict(list)
    for game in games:
        if set(game.pair) == {bot, opponent}:
            by_slot[game.slot].append(game.points_for(bot))
    return {slot: statistics.fmean(points) for slot, points in by_slot.items()}


def _quality_difference(
    bot: QualityResult | None, baseline: QualityResult | None
) -> QualityComparison | None:
    """Return the two bots' quality side by side; ``None`` unless both were judged."""
    if bot is None or baseline is None:
        return None
    difference = bot.mean_loss - baseline.mean_loss
    interval = None
    if bot.loss_se is not None and baseline.loss_se is not None:
        margin = _Z95 * math.hypot(bot.loss_se, baseline.loss_se)
        interval = Interval(low=difference - margin, high=difference + margin)
    return QualityComparison(
        loss=bot.mean_loss,
        baseline_loss=baseline.mean_loss,
        difference=difference,
        interval=interval,
        blunder_rate=bot.blunder_rate,
        baseline_blunder_rate=baseline.blunder_rate,
        hit_rate=bot.hit_rate,
        baseline_hit_rate=baseline.hit_rate,
        judge_hit_rate=bot.judge_hit_rate,
    )


def build_report(
    games: Sequence[Game],
    judgements: Sequence[Judgement] = (),
    *,
    judge: str = "",
    examples: int = 3,
) -> TournamentReport:
    """Gather the report of a tournament.

    :param games: The games, from :func:`load_games`.
    :param judgements: The judged decisions of those games, if the judge ran.
    :param judge: What the judge was, for the page.
    :param examples: How many of the largest mistakes to keep for each bot that asked
        a model.
    """
    costs = cost_results(games)
    asked = {cost.bot for cost in costs}
    worst = sorted(
        (item for item in judgements if item.bot in asked and not item.fallback),
        key=lambda item: -item.loss,
    )
    kept: dict[str, int] = defaultdict(int)
    mistakes: list[Mistake] = []
    for item in worst:
        if kept[item.bot] < examples:
            kept[item.bot] += 1
            mistakes.append(
                Mistake(
                    bot=item.bot,
                    game=item.game,
                    step=item.step,
                    loss=item.loss,
                    chosen=item.chosen,
                    best=item.valuation.best,
                    comment=item.comment,
                )
            )
    bots = bot_results(games)
    common_benchmarks, common = common_results(
        games, [cost.bot for cost in costs], [r.bot for r in bots if r.bot not in asked]
    )
    quality = quality_results(judgements)
    return TournamentReport(
        games=tuple(games),
        bots=bots,
        pairs=pair_results(games),
        costs=costs,
        quality=quality,
        mistakes=tuple(mistakes),
        judge=judge,
        common_benchmarks=common_benchmarks,
        common=common,
        comparisons=compare_strategies(games, quality),
    )


def _signed(value: float) -> str:
    """Write a number with its sign, to two decimals."""
    return f"{value:+.2f}"


def _span(interval: Interval | None, *, fmt: str = "+.2f") -> str:
    """Write an interval, or a dash when there is none."""
    if interval is None:
        return "n/a"
    return f"{interval.low:{fmt}} to {interval.high:{fmt}}"


def _percent(value: float) -> str:
    """Write a share as a whole percent."""
    return f"{value:.0%}"


def _table(header: Sequence[str], rows: Iterable[Sequence[str]]) -> list[str]:
    """Write a Markdown table, the first column left-aligned and the rest right."""
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "|".join(["---", *["---:"] * (len(header) - 1)]) + "|",
    ]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return lines


def format_markdown(report: TournamentReport) -> str:
    """Write the report as Markdown: its tables, ready for the page.

    :param report: What :func:`build_report` gathered.
    :return: The text, without a final newline.
    """
    complete = sum(game.complete for game in report.games)
    sections = [
        [
            f"{len(report.games)} games recorded, {complete} played to the end; the "
            f"recorded model calls cost {report.total_cost:.2f} dollars."
        ],
        ["### Points per game, all opponents pooled", "", *_results_table(report)],
        ["### Head to head", "", *_pairs_table(report)],
        ["### Against the benchmarks", "", *_benchmarks_table(report)],
        ["### Cost and latency", "", *_costs_table(report)],
    ]
    if report.quality:
        sections.append(["### Move quality", "", *_quality_table(report)])
    if report.comparisons:
        sections.append(
            [
                "### Against the same model without strategy notes",
                "",
                *_comparisons_table(report),
            ]
        )
    if report.mistakes:
        sections.append(["### Largest mistakes", "", *_mistakes_list(report)])
    return "\n\n".join("\n".join(lines) for lines in sections)


def _results_table(report: TournamentReport) -> list[str]:
    """Write each bot's pooled results."""
    rows = [
        (
            f"`{result.bot}`",
            str(result.games),
            f"{result.wins} ({_percent(result.win_rate)})",
            _signed(result.points_per_game),
            _span(result.points_interval),
        )
        for result in report.bots
    ]
    return _table(("Bot", "Games", "Won", "Points per game", "95% interval"), rows)


def _pairs_table(report: TournamentReport) -> list[str]:
    """Write each pair's results from the first bot's side."""
    rows = [
        (
            f"`{pair.first}` v `{pair.second}`",
            str(pair.result.games),
            f"{pair.result.wins}-{pair.result.games - pair.result.wins}",
            _signed(pair.result.points_per_game),
            _span(pair.result.points_interval),
        )
        for pair in report.pairs
    ]
    return _table(
        ("Pair", "Games", "First won", "First's points per game", "95% interval"), rows
    )


def _benchmarks_table(report: TournamentReport) -> list[str]:
    """Write each model's points per game against every bot that asked no model.

    With benchmarks that every model met, the table ends with the pooled results
    against them, the models in that order: the comparison that is fair.
    """
    benchmarks = [
        result.bot for result in report.bots if result.bot not in report.models
    ]
    pairs = {frozenset((pair.first, pair.second)): pair for pair in report.pairs}
    pooled = {result.bot: result for result in report.common}
    models = [result.bot for result in report.common] or list(report.models)
    rows: list[list[str]] = []
    for model in models:
        row = [f"`{model}`"]
        for benchmark in benchmarks:
            pair = pairs.get(frozenset((model, benchmark)))
            if pair is None:
                row.append("")
                continue
            result = _result_for(pair, model)
            row.append(
                f"{_signed(result.points_per_game)} ({_span(result.points_interval)}), "
                f"{result.games} games"
            )
        if report.common:
            both = pooled[model]
            row.append(
                f"**{_signed(both.points_per_game)}** ({_span(both.points_interval)}), "
                f"{both.games} games"
            )
        rows.append(row)
    header = [f"v `{name}`" for name in benchmarks]
    if report.common:
        header.append(
            "Pooled v " + " and ".join(f"`{name}`" for name in report.common_benchmarks)
        )
    return _table(("Model", *header), rows)


def _result_for(pair: PairResult, bot: str) -> BotResult:
    """Return a pair's result from ``bot``'s side."""
    first = pair.result
    if bot == pair.first:
        return first
    points = -first.points
    return BotResult(
        bot=bot,
        games=first.games,
        wins=first.games - first.wins,
        win_interval=wilson_interval(first.games - first.wins, first.games),
        points=points,
        points_per_game=-first.points_per_game,
        points_interval=(
            None
            if first.points_interval is None
            else Interval(
                low=-first.points_interval.high, high=-first.points_interval.low
            )
        ),
        units=first.units,
    )


def _costs_table(report: TournamentReport) -> list[str]:
    """Write what each model's calls cost and how long they took."""
    rows = [
        (
            f"`{cost.bot}`",
            f"{cost.calls_per_game:.1f}",
            f"{cost.output_per_call:,.0f}",
            f"{cost.fallbacks} ({_percent(cost.fallback_rate)})",
            f"{cost.cost_usd:.3f}",
            f"{cost.cost_per_game:.4f}",
            "n/a" if cost.cost_per_win is None else f"{cost.cost_per_win:.4f}",
            _seconds(cost.latency_mean),
            _seconds(cost.latency_median),
            _seconds(cost.latency_p90),
        )
        for cost in report.costs
    ]
    return _table(
        (
            "Model",
            "Calls per game",
            "Output tokens per call",
            "Fallbacks",
            "Total, $",
            "Per game, $",
            "Per game won, $",
            "Mean s",
            "Median s",
            "90th pct s",
        ),
        rows,
    )


def _seconds(value: float | None) -> str:
    """Write a latency in seconds."""
    return "n/a" if value is None else f"{value:.1f}"


def _quality_table(report: TournamentReport) -> list[str]:
    """Write each bot's move quality."""
    rows = [
        (
            f"`{quality.bot}`",
            str(quality.judged),
            f"{quality.mean_loss * _MILLI:.1f}",
            _span(
                None
                if quality.loss_interval is None
                else Interval(
                    low=quality.loss_interval.low * _MILLI,
                    high=quality.loss_interval.high * _MILLI,
                ),
                fmt=".1f",
            ),
            _percent(quality.blunder_rate),
            _percent(quality.best_rate),
            f"{_percent(quality.hit_rate)} ({_percent(quality.judge_hit_rate)})",
            f"{quality.fallbacks} ({_percent(quality.fallback_rate)})",
        )
        for quality in report.quality
    ]
    return [
        f"Judge: {report.judge}",
        "",
        *_table(
            (
                "Bot",
                "Plays judged",
                "Equity lost per play, mp",
                "95% interval, mp",
                f"Blunders (over {BLUNDER:g})",
                "Equal to the judge's",
                "Plays that hit (judge's)",
                "Fallbacks",
            ),
            rows,
        ),
    ]


def _comparisons_table(report: TournamentReport) -> list[str]:
    """Write each strategy bot beside its baseline, over the same dice."""
    rows = [
        (
            f"`{item.bot}`"
            if "[" not in item.baseline
            else f"`{item.bot}` against `{item.baseline}`",
            f"`{item.opponent}`",
            str(item.units),
            f"{_signed(item.baseline_points)} to {_signed(item.points)}",
            f"{_signed(item.difference)} ({_span(item.interval)})",
            *_loss_cells(item),
        )
        for item in report.comparisons
    ]
    return _table(
        (
            "Bot",
            "Opponent",
            "Units",
            "Points per game, without to with",
            "Paired difference (95% interval)",
            "Equity lost per play, mp, without to with",
            "Difference, mp (95% interval)",
            "Blunders, without to with",
            "Plays that hit, without to with (judge's)",
        ),
        rows,
    )


def _loss_cells(item: StrategyComparison) -> tuple[str, str, str, str]:
    """Write the quality cells of a comparison: blank when the judge did not run."""
    quality = item.quality
    if quality is None:
        return ("", "", "", "")
    interval = quality.interval
    span = (
        ""
        if interval is None
        else " ("
        + _span(
            Interval(low=interval.low * _MILLI, high=interval.high * _MILLI), fmt=".1f"
        )
        + ")"
    )
    return (
        f"{quality.baseline_loss * _MILLI:.1f} to {quality.loss * _MILLI:.1f}",
        f"{quality.difference * _MILLI:+.1f}{span}",
        f"{_percent(quality.baseline_blunder_rate)} to "
        f"{_percent(quality.blunder_rate)}",
        f"{_percent(quality.baseline_hit_rate)} to {_percent(quality.hit_rate)} "
        f"({_percent(quality.judge_hit_rate)})",
    )


def _mistakes_list(report: TournamentReport) -> list[str]:
    """Write each model's largest mistakes, with its comment."""
    lines: list[str] = []
    for mistake in report.mistakes:
        said = "no comment" if mistake.comment is None else f'"{mistake.comment}"'
        lines.append(
            f"- `{mistake.bot}`, {mistake.game} step {mistake.step}: played "
            f"`{mistake.chosen}`, the judge preferred `{mistake.best}`; equity lost "
            f"{mistake.loss * _MILLI:.0f} mp. It said: {said}"
        )
    return lines


def report_json(report: TournamentReport) -> str:
    """Write the report's figures as JSON, for other programs and for the record.

    :param report: What :func:`build_report` gathered.
    :return: The document, with a final newline; the same report gives the same text.
    """
    document = {
        "games": len(report.games),
        "complete": sum(game.complete for game in report.games),
        "total_cost_usd": round(report.total_cost, 6),
        "judge": report.judge,
        "bots": [_result_json(result) for result in report.bots],
        "common_benchmarks": list(report.common_benchmarks),
        "common": [_result_json(result) for result in report.common],
        "pairs": [
            {"first": pair.first, "second": pair.second, **_result_json(pair.result)}
            for pair in report.pairs
        ],
        "costs": [_cost_json(cost) for cost in report.costs],
        "quality": [_quality_json(quality) for quality in report.quality],
        "strategy_comparisons": [_comparison_json(item) for item in report.comparisons],
        "mistakes": [
            {
                "bot": mistake.bot,
                "game": mistake.game,
                "step": mistake.step,
                "loss": round(mistake.loss, 6),
                "chosen": mistake.chosen,
                "best": mistake.best,
                "comment": mistake.comment,
            }
            for mistake in report.mistakes
        ],
    }
    return json.dumps(document, indent=1) + "\n"


def _interval_json(interval: Interval | None) -> list[float] | None:
    """Write an interval as its two ends, or ``None``."""
    return (
        None if interval is None else [round(interval.low, 4), round(interval.high, 4)]
    )


def _result_json(result: BotResult) -> dict[str, object]:
    """Write a bot's results."""
    return {
        "bot": result.bot,
        "games": result.games,
        "wins": result.wins,
        "win_interval": _interval_json(result.win_interval),
        "points": result.points,
        "points_per_game": round(result.points_per_game, 4),
        "points_interval": _interval_json(result.points_interval),
        "units": result.units,
    }


def _cost_json(cost: CostResult) -> dict[str, object]:
    """Write a model's cost and latency."""
    return {
        "bot": cost.bot,
        "games": cost.games,
        "calls": cost.calls,
        "fallbacks": cost.fallbacks,
        "cost_usd": round(cost.cost_usd, 6),
        "game_cost_usd": round(cost.game_cost_usd, 6),
        "wins": cost.wins,
        "input_tokens": cost.input_tokens,
        "output_tokens": cost.output_tokens,
        "cache_tokens": cost.cache_tokens,
        "latency_mean": cost.latency_mean,
        "latency_median": cost.latency_median,
        "latency_p90": cost.latency_p90,
    }


def _comparison_json(item: StrategyComparison) -> dict[str, object]:
    """Write a strategy bot's comparison with its baseline."""
    quality = item.quality
    return {
        "bot": item.bot,
        "baseline": item.baseline,
        "strategy": item.strategy,
        "opponent": item.opponent,
        "units": item.units,
        "points": round(item.points, 4),
        "baseline_points": round(item.baseline_points, 4),
        "difference": round(item.difference, 4),
        "interval": _interval_json(item.interval),
        "quality": (
            None
            if quality is None
            else {
                "loss": round(quality.loss, 6),
                "baseline_loss": round(quality.baseline_loss, 6),
                "difference": round(quality.difference, 6),
                "interval": _interval_json(quality.interval),
                "blunder_rate": round(quality.blunder_rate, 4),
                "baseline_blunder_rate": round(quality.baseline_blunder_rate, 4),
                "hit_rate": round(quality.hit_rate, 4),
                "baseline_hit_rate": round(quality.baseline_hit_rate, 4),
                "judge_hit_rate": round(quality.judge_hit_rate, 4),
            }
        ),
    }


def _quality_json(quality: QualityResult) -> dict[str, object]:
    """Write a bot's move quality."""
    return {
        "bot": quality.bot,
        "decisions": quality.decisions,
        "fallbacks": quality.fallbacks,
        "judged": quality.judged,
        "mean_loss": round(quality.mean_loss, 6),
        "loss_interval": _interval_json(quality.loss_interval),
        "blunders": quality.blunders,
        "best": quality.best,
        "hits": quality.hits,
        "judge_hits": quality.judge_hits,
    }
