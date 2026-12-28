"""An engine's aids to the LLM players: an advisor and solved examples (BG-91).

The ``advice``, ``explain`` and ``examples`` strategies hand an LLM player an engine's
work instead of strategy notes (:mod:`backgammon_ai.advice`). This module computes it:

- :class:`EngineAdvisor` ranks a decision's legal plays with a TD network searched 0
  or 1 ply, the way the judge values them (:mod:`backgammon_ai.arena.llm_judge`), and
  adds the network's chances of a win and of a gammon after each play;
- :class:`ExampleBank` holds positions an engine solved, read from a gzipped JSON
  Lines file that :func:`write_bank` makes from recorded games, and finds the ones
  closest to a decision with the same roll: the fewest checkers to move from one
  position's counts to the other's.

The network is imported when an advisor is built, so the arena's other bots never
import numpy.
"""

import gzip
import hashlib
import json
from collections.abc import Iterable, Iterator, Mapping, Sequence
from functools import cache
from pathlib import Path
from typing import Final

from backgammon_ai.advice import Example, RankedPlay
from backgammon_ai.arena.recording import read_record, walk_session
from backgammon_ai.decisions import DecisionKind, DecisionRequest, pending_decision
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.model_names import (
    CHAMPION_NAME,
    display_name,
    installed_models,
    model_folder,
)
from backgammon_ai.notation import play_notation
from backgammon_ai.search import (
    DEFAULT_TOP_K,
    Evaluator,
    FastExpectiminimax,
    Position,
    TranspositionTable,
    child,
)
from backgammon_engine import OFF

__all__ = [
    "ADVISOR_DEFAULT",
    "EXAMPLES",
    "EngineAdvisor",
    "ExampleBank",
    "advisor_named",
    "bank_at",
    "write_bank",
]

ADVISOR_DEFAULT: Final = "td-expert-deep-1ply"
"""The advisor unless told: the expert inputs' two-layer network at 1 ply (BG-88)."""

EXAMPLES: Final = 3
"""How many solved positions a decision is shown."""

_CHAMPION_BOTS: Final = {"td-0ply": 0, "td-1ply": 1}
"""The champion's own bot names, and their depth."""

_SUFFIXES: Final = {"-0ply": 0, "-1ply": 1}
"""A named model's bot names end in one of these."""

_DIGEST: Final = 16
"""How many hexadecimal digits of a SHA-256 name a model or a bank."""


class EngineAdvisor:
    """Ranks a decision's legal plays with a TD network, for the LLM players.

    Every legal play is searched, none filtered at the root, as the judge does, so
    its ranking is the judge's for the same network and depth.

    :param name: A TD bot of the arena at 0 or 1 ply: ``td-0ply`` and ``td-1ply``
        (the champion) or ``<model>-0ply`` and ``<model>-1ply`` for a named model.
    :raises InvalidConfigurationError: If the name is not such a bot, or its model
        cannot be loaded.
    """

    __slots__ = ("_evaluator", "digest", "label", "name", "plies")

    def __init__(self, name: str = ADVISOR_DEFAULT) -> None:
        """Load the network the bot plays on."""
        model, plies = _advisor_model(name)
        from backgammon_ai.td import (  # noqa: PLC0415 - numpy, for the network only
            ModelFileError,
            TDEvaluator,
        )

        folder = model_folder(model)
        try:
            self._evaluator: Evaluator = TDEvaluator.from_folder(folder)
            manifest = (folder / "manifest.json").read_bytes()
        except (ModelFileError, OSError) as error:
            msg = f"the advisor {name} cannot load its model: {error}"
            raise InvalidConfigurationError(msg) from error
        self.name = name
        self.plies = plies
        self.label = display_name(model, plies)
        self.digest = hashlib.sha256(manifest).hexdigest()[:_DIGEST]

    def rank(self, request: DecisionRequest) -> list[RankedPlay]:
        """Return every legal play of ``request``, the network's best first.

        Plays of equal value keep their order in the request.

        :param request: A play decision.
        :return: One ranked play per legal play.
        """
        board = request.game.board
        side = request.side
        position = Position(
            on_roll=board.counts(side), opponent=board.counts(side.opponent)
        )
        search = FastExpectiminimax(
            self._evaluator, top_k=DEFAULT_TOP_K, variant=board.variant
        )
        table = TranspositionTable()
        children = [child(position, play) for play in request.plays]
        equities = [
            -search.position_value(after, plies=self.plies, table=table)
            for after in children
        ]
        chances = self._chances(children)
        ranked = [
            RankedPlay(play_id=play_id, equity=equity, win=win, gammon=gammon)
            for play_id, (equity, (win, gammon)) in enumerate(
                zip(equities, chances, strict=True)
            )
        ]
        return sorted(ranked, key=lambda play: -play.equity)

    def _chances(self, children: Sequence[Position]) -> list[tuple[float, float]]:
        """Return the mover's chances of a win and of a gammon after each play."""
        from backgammon_ai.td import TDEvaluator  # noqa: PLC0415 - numpy

        assert isinstance(self._evaluator, TDEvaluator)  # noqa: S101 - built above
        going = [after for after in children if not _finished(after)]
        found = iter(self._evaluator.probabilities(going))
        chances: list[tuple[float, float]] = []
        for after in children:
            if _finished(after):
                gammon = 1.0 if after.on_roll[OFF] == 0 else 0.0
                chances.append((1.0, gammon))
            else:
                theirs = next(found)
                chances.append((1.0 - theirs.win, theirs.lose_gammon))
        return chances


class ExampleBank:
    """Positions an engine solved, found by their likeness to a decision.

    :param examples: The solved positions; one of each position and roll is kept.
    :param label: What the records call the bank.
    :param digest: A hash of the bank's file.
    """

    __slots__ = ("_by_roll", "digest", "label")

    def __init__(self, examples: Iterable[Example], *, label: str, digest: str) -> None:
        """Keep one example of each position and roll, filed by roll."""
        by_roll: dict[tuple[int, int], dict[tuple[tuple[int, ...], ...], Example]] = {}
        for example in examples:
            key = (example.on_roll, example.opponent)
            by_roll.setdefault(example.dice, {}).setdefault(key, example)
        self._by_roll = {roll: tuple(kept.values()) for roll, kept in by_roll.items()}
        self.label = label
        self.digest = digest

    def __len__(self) -> int:
        """How many solved positions the bank holds."""
        return sum(len(examples) for examples in self._by_roll.values())

    @classmethod
    def load(cls, path: Path) -> "ExampleBank":
        """Read a bank that :func:`write_bank` wrote.

        :param path: The ``.jsonl.gz`` file.
        :raises InvalidConfigurationError: If it cannot be read, holds a line that is
            not a solved position, or holds none.
        """
        try:
            raw = path.read_bytes()
            text = gzip.decompress(raw).decode("utf-8")
            examples = [
                _example(json.loads(line)) for line in text.splitlines() if line.strip()
            ]
        except (OSError, ValueError, KeyError, TypeError) as error:
            msg = f"the example bank {path} cannot be read: {type(error).__name__}"
            raise InvalidConfigurationError(msg) from error
        if not examples:
            msg = f"the example bank {path} holds no position"
            raise InvalidConfigurationError(msg)
        label = path.name.removesuffix(".gz").removesuffix(".jsonl")
        digest = hashlib.sha256(raw).hexdigest()[:_DIGEST]
        return cls(examples, label=label, digest=digest)

    def similar(self, request: DecisionRequest, count: int = EXAMPLES) -> list[Example]:
        """Return the ``count`` positions closest to ``request``'s, with its roll.

        :param request: A play decision.
        :param count: How many to return at most.
        :return: The closest first, ties in the bank's order; none for no dice.
        """
        dice = request.game.dice
        if dice is None:
            return []
        roll = (max(dice.first, dice.second), min(dice.first, dice.second))
        board = request.game.board
        mine = board.counts(request.side)
        theirs = board.counts(request.side.opponent)
        candidates = self._by_roll.get(roll, ())
        return sorted(candidates, key=lambda example: _distance(example, mine, theirs))[
            :count
        ]


@cache
def advisor_named(name: str) -> EngineAdvisor:
    """Return the advisor for a bot's name, loaded once per process."""
    return EngineAdvisor(name)


@cache
def bank_at(path: str) -> ExampleBank:
    """Return the bank in a file, read once per process."""
    return ExampleBank.load(Path(path))


def write_bank(records: Iterable[Path], advisor: EngineAdvisor, out: Path) -> int:
    """Solve every decision with a choice in recorded games, and write the bank.

    :param records: Record files the arena wrote (``--record``).
    :param advisor: The engine that ranks each decision's plays.
    :param out: The ``.jsonl.gz`` file to write.
    :return: How many positions were written.
    :raises InvalidRecordError: If a record cannot be read or replayed.
    """
    written = 0
    with gzip.open(out, "wt", encoding="utf-8") as stream:
        for line in _bank_lines(records, advisor):
            stream.write(json.dumps(line, separators=(",", ":")) + "\n")
            written += 1
    return written


def _bank_lines(
    records: Iterable[Path], advisor: EngineAdvisor
) -> Iterator[dict[str, object]]:
    """Yield one solved position per decision with at least two plays."""
    for path in records:
        record = read_record(path)
        settings = record.settings
        for _, lines in record.sessions():
            for line, state in walk_session(settings, lines):
                if line.get("kind") != "play" or line.get("forced"):
                    continue
                request = pending_decision(state)
                if request is None or request.kind is not DecisionKind.PLAY:
                    continue
                if len(request.plays) < 2 or request.game.dice is None:  # noqa: PLR2004
                    continue
                yield _solved(request, advisor.rank(request))


def _solved(
    request: DecisionRequest, ranking: Sequence[RankedPlay]
) -> dict[str, object]:
    """Write a decision and its two best plays as a line of the bank."""
    board = request.game.board
    dice = request.game.dice
    assert dice is not None  # noqa: S101 - checked by the caller
    best, second = ranking[0], ranking[1]
    return {
        "on_roll": list(board.counts(request.side)),
        "opponent": list(board.counts(request.side.opponent)),
        "dice": [max(dice.first, dice.second), min(dice.first, dice.second)],
        "best": play_notation(request.plays[best.play_id]),
        "second": play_notation(request.plays[second.play_id]),
        "margin": round(best.equity - second.equity, 6),
    }


def _example(data: Mapping[str, object]) -> Example:
    """Read a line of the bank."""
    on_roll = data["on_roll"]
    opponent = data["opponent"]
    dice = data["dice"]
    best = data["best"]
    second = data["second"]
    margin = data["margin"]
    if not (
        isinstance(on_roll, list)
        and isinstance(opponent, list)
        and isinstance(dice, list)
        and len(dice) == 2  # noqa: PLR2004 - two dice
        and isinstance(best, str)
        and isinstance(second, str)
        and isinstance(margin, int | float)
    ):
        msg = "a line of the bank is not a solved position"
        raise TypeError(msg)
    return Example(
        on_roll=tuple(int(count) for count in on_roll),
        opponent=tuple(int(count) for count in opponent),
        dice=(int(dice[0]), int(dice[1])),
        best=best,
        second=second,
        margin=float(margin),
    )


def _distance(example: Example, mine: Sequence[int], theirs: Sequence[int]) -> int:
    """Count the checkers by which two positions' counts differ, both sides'."""
    return sum(abs(a - b) for a, b in zip(example.on_roll, mine, strict=True)) + sum(
        abs(a - b) for a, b in zip(example.opponent, theirs, strict=True)
    )


def _finished(position: Position) -> bool:
    """Whether the side that has just played has borne off all its checkers."""
    return sum(position.opponent) == position.opponent[OFF]


def _advisor_model(name: str) -> tuple[str, int]:
    """Return the model and the depth of an advisor's bot name."""
    if name in _CHAMPION_BOTS:
        return CHAMPION_NAME, _CHAMPION_BOTS[name]
    for suffix, plies in _SUFFIXES.items():
        model = name.removesuffix(suffix)
        if model != name and model in installed_models():
            return model, plies
    msg = (
        f"an advisor is a TD bot at 0 or 1 ply, such as td-1ply or {ADVISOR_DEFAULT}, "
        f"not {name!r}"
    )
    raise InvalidConfigurationError(msg)
