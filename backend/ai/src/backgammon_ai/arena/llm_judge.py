"""The judge of a recorded tournament: how much equity each play gave away (BG-83).

A record holds each decision's command, not its position, but the position is the
engine's to rebuild: :func:`~backgammon_ai.arena.recording.walk_session` replays a
game and hands over the match before every step. For each step in which a seat chose
among several plays, the judge values every legal play with an evaluator (the TD
champion in the tournament) searched ``plies`` deep, and records how far the play made
fell short of the best one:

- ``loss``, the **equity lost**: the value of the judge's best play less the value of
  the chosen one, in points per game of a cubeless money game, never negative. GNU
  Backgammon reports it in millipoints (thousandths);
- the judge's best play, in notation, and its value.

Forced decisions (one legal play) are not judged, since nobody chose. A decision whose
play came from the fallback bot is marked: the model did not make it.

The values are the same on every machine, and the search is the expensive part of a
report, so :class:`JudgementCache` keeps them in a file between runs: a decision is
named by its game and step, and a cache is used only for the judge and depth it was
made with.
"""

import gzip
import json
import zlib
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol

from backgammon_ai.arena.errors import ArenaError
from backgammon_ai.arena.recording import CallRecord, InvalidRecordError, walk_session
from backgammon_ai.decisions import DecisionRequest, pending_decision
from backgammon_ai.notation import play_notation
from backgammon_ai.search import (
    DEFAULT_TOP_K,
    Evaluator,
    FastExpectiminimax,
    Position,
    TranspositionTable,
    child,
)
from backgammon_engine import MatchSettings, MatchState

__all__ = [
    "CACHE_FORMAT",
    "Judge",
    "Judgement",
    "JudgementCache",
    "Valuation",
    "Valuer",
    "judge_session",
]

CACHE_FORMAT: Final = 1
"""The version of the cache file's format."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Valuation:
    """What the judge found for one decision: the value of its best play.

    :param plays: How many legal plays there were.
    :param loss: The equity the play made gave away against the best one.
    :param best: The best play, in notation.
    :param equity: The best play's value for the side that played it.
    """

    plays: int
    loss: float
    best: str
    equity: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Judgement:
    """One judged decision of a recorded game.

    :param game: The game's name: its source and index.
    :param step: The step's number in the game.
    :param bot: The bot that decided.
    :param chosen: The play made, in notation.
    :param valuation: What the judge found.
    :param fallback: Whether the fallback bot played instead of the model.
    :param model: The model that answered the decision, if it asked one.
    :param comment: The model's comment on its play, if the play stood.
    """

    game: str
    step: int
    bot: str
    chosen: str
    valuation: Valuation
    fallback: bool
    model: str | None
    comment: str | None

    @property
    def loss(self) -> float:
        """The equity the play gave away."""
        return self.valuation.loss

    @property
    def is_best(self) -> bool:
        """Whether the play made is worth as much as the judge's best."""
        return self.valuation.loss <= _EQUAL


_EQUAL: Final = 1e-9
"""Plays whose values differ by less are equal: transpositions value the same."""


class Valuer(Protocol):
    """Anything that values a decision's plays: :class:`Judge`, or an outside engine's.

    The report needs no more than this, so a judge built on another program, GNU
    Backgammon for one (``backend/ai/scripts/gnubg_judge.py``, BG-92), reads the same
    records into the same judgements.
    """

    def value(self, request: DecisionRequest, chosen: int) -> Valuation:
        """Value every play of ``request`` and say how far ``chosen`` fell short.

        :param request: The decision: a play request, with its legal plays.
        :param chosen: The id of the play made.
        :return: The best play's value, and the loss of the one made.
        """
        ...


class Judge:
    """Values every legal play of a decision, by search over an evaluator.

    The root is never filtered: each legal play is searched ``plies`` deep, so a play
    the 0-ply values would have left out is valued as the others are. ``top_k`` filters
    the nodes below the root, as the search bots' do, and matters from 2 plies on.

    :param evaluator: Values the positions the search stops at.
    :param name: What the judge is called, in the cache and the report.
    :param plies: How many plies to look past each play: 1 weighs the opponent's 21
        rolls and best replies; 0 is the evaluator's own greedy value.
    :param top_k: How many plays to search at each node below the root.
    """

    __slots__ = ("evaluator", "name", "plies", "top_k")

    def __init__(
        self,
        evaluator: Evaluator,
        *,
        name: str = "judge",
        plies: int = 1,
        top_k: int = DEFAULT_TOP_K,
    ) -> None:
        """Keep the evaluator, its name and the search's settings."""
        self.evaluator = evaluator
        self.name = name
        self.plies = plies
        self.top_k = top_k

    def value(self, request: DecisionRequest, chosen: int) -> Valuation:
        """Value every play of ``request`` and say how far ``chosen`` fell short.

        :param request: The decision: a play request, with its legal plays.
        :param chosen: The id of the play made.
        :return: The best play's value, and the loss of the one made.
        """
        board = request.game.board
        side = request.side
        position = Position(
            on_roll=board.counts(side), opponent=board.counts(side.opponent)
        )
        search = FastExpectiminimax(
            self.evaluator, top_k=self.top_k, variant=board.variant
        )
        table = TranspositionTable()
        plays = request.plays
        scores = [
            -search.position_value(child(position, play), plies=self.plies, table=table)
            for play in plays
        ]
        best_id = max(range(len(scores)), key=lambda play_id: scores[play_id])
        return Valuation(
            plays=len(plays),
            loss=max(0.0, scores[best_id] - scores[chosen]),
            best=play_notation(plays[best_id]),
            equity=scores[best_id],
        )


class JudgementCache:
    """The valuations of earlier runs, by decision, for one judge and depth.

    :param judge: The judge's name.
    :param plies: The depth it searched.
    """

    __slots__ = ("_found", "_judge", "_plies", "_valuations")

    def __init__(self, judge: str, plies: int) -> None:
        """Start empty."""
        self._judge = judge
        self._plies = plies
        self._valuations: dict[str, Valuation] = {}
        self._found = 0

    def get(self, key: str) -> Valuation | None:
        """Return the valuation of decision ``key``, or ``None`` if it is not held."""
        found = self._valuations.get(key)
        if found is not None:
            self._found += 1
        return found

    def put(self, key: str, valuation: Valuation) -> None:
        """Hold the valuation of decision ``key``."""
        self._valuations[key] = valuation

    def __len__(self) -> int:
        """How many valuations are held."""
        return len(self._valuations)

    @property
    def found(self) -> int:
        """How many times :meth:`get` found what it was asked for."""
        return self._found

    def save(self, path: Path) -> None:
        """Write the cache to ``path`` as gzipped JSON Lines.

        The file holds a header, then one line for each valuation, in key order.

        :raises ArenaError: If the file cannot be written.
        """
        header = {
            "type": "header",
            "format": CACHE_FORMAT,
            "judge": self._judge,
            "plies": self._plies,
        }
        lines = [json.dumps(header, separators=(",", ":"))]
        for key in sorted(self._valuations):
            valuation = self._valuations[key]
            entry = {
                "k": key,
                "plays": valuation.plays,
                "loss": round(valuation.loss, 6),
                "best": valuation.best,
                "equity": round(valuation.equity, 6),
            }
            lines.append(json.dumps(entry, separators=(",", ":")))
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with (
                path.open("wb") as raw,
                gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as stream,
            ):
                stream.write(("\n".join(lines) + "\n").encode("utf-8"))
        except OSError as error:
            msg = f"cannot write the judgements {path}: {error.strerror}"
            raise ArenaError(msg) from error

    @classmethod
    def load(cls, path: Path, judge: str, plies: int) -> "JudgementCache":
        """Read a cache file; an empty cache if it is missing or another judge's.

        :param path: The file :meth:`save` wrote.
        :param judge: The judge's name: a file made by another is not used.
        :param plies: The depth: a file made at another is not used.
        :raises ArenaError: If the file exists but is not a cache this code wrote.
        """
        cache = cls(judge, plies)
        if not path.exists():
            return cache
        try:
            with gzip.open(path, "rt", encoding="utf-8") as stream:
                header, *entries = (json.loads(text) for text in stream)
            if header.get("format") != CACHE_FORMAT:
                raise ValueError(header)
            if (header.get("judge"), header.get("plies")) != (judge, plies):
                return cache
            for entry in entries:
                cache.put(
                    str(entry["k"]),
                    Valuation(
                        plays=int(entry["plays"]),
                        loss=float(entry["loss"]),
                        best=str(entry["best"]),
                        equity=float(entry["equity"]),
                    ),
                )
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            msg = f"the judgements {path} are not a cache this program wrote"
            raise ArenaError(msg) from error
        return cache


def judge_session(  # noqa: PLR0913 (a session's parts, all keyword-only)
    game: str,
    settings: MatchSettings,
    lines: Iterable[Mapping[str, object]],
    judge: Valuer,
    *,
    white: str,
    black: str,
    cache: JudgementCache | None = None,
    sample: int = 1,
) -> Iterator[Judgement]:
    """Judge every decision with a choice in one recorded game, in order.

    :param game: The game's name, which names its decisions in the cache.
    :param settings: The rules of the game.
    :param lines: The game's lines.
    :param judge: Values the plays.
    :param white: The bot that played White.
    :param black: The bot that played Black.
    :param cache: Earlier valuations, read first and added to; none by default.
    :param sample: Judge one decision in this many: those whose name's checksum is
        divisible by it, so the same decisions are chosen on every run; 1 judges all.
    :return: One judgement for each step of kind ``play`` that no rule forced.
    :raises InvalidRecordError: If a play step does not say its side, its notation or
        its play, or the game's position awaits no play there.
    """
    for line, state in walk_session(settings, lines):
        if line.get("kind") != "play" or line.get("forced"):
            continue
        step = _whole(line, "n")
        key = f"{game}|{step}"
        if zlib.crc32(key.encode()) % sample:
            continue
        valuation = None if cache is None else cache.get(key)
        if valuation is None:
            valuation = judge.value(_request(state), _play_id(line))
            if cache is not None:
                cache.put(key, valuation)
        calls = [CallRecord.from_json(call) for call in _calls(line)]
        stood = [call for call in calls if call.fallback is None]
        yield Judgement(
            game=game,
            step=step,
            bot=white if line.get("side") == "white" else black,
            chosen=_text(line, "notation"),
            valuation=valuation,
            fallback=len(stood) < len(calls),
            model=calls[-1].model if calls else None,
            comment=stood[-1].comment if stood else None,
        )


def _request(state: MatchState) -> DecisionRequest:
    """Return the decision the match awaits, which a play step must follow."""
    request = pending_decision(state)
    if request is None:
        msg = "a play step of the record comes where no decision is awaited"
        raise InvalidRecordError(msg)
    return request


def _calls(line: Mapping[str, object]) -> list[Mapping[str, object]]:
    """Return the calls of a step, as the JSON objects they were written as."""
    calls = line.get("calls")
    if not isinstance(calls, list) or not all(isinstance(call, dict) for call in calls):
        msg = "a step of the record holds no list of calls"
        raise InvalidRecordError(msg)
    return calls


def _whole(line: Mapping[str, object], key: str) -> int:
    """Return a whole number of a step."""
    value = line.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        msg = f"a step of the record holds no whole number {key}"
        raise InvalidRecordError(msg)
    return value


def _text(line: Mapping[str, object], key: str) -> str:
    """Return a text of a step."""
    value = line.get(key)
    if not isinstance(value, str):
        msg = f"a step of the record holds no text {key}"
        raise InvalidRecordError(msg)
    return value


def _play_id(line: Mapping[str, object]) -> int:
    """Return the id of the play a step's command chose."""
    command = line.get("command")
    if not isinstance(command, dict) or command.get("type") != "SubmitPlay":
        msg = "a play step of the record does not submit a play"
        raise InvalidRecordError(msg)
    return _whole(command, "play_id")
