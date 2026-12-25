"""The gating report: what a gate played, how it ended, and the file that records it.

One JSON file for each gate, ``gate-0001.json``, ``gate-0002.json`` and so on, in the
candidate's ``gating`` folder (:func:`report_path`); spec BG-55, Q006. It states the
games, the seed, the points per game with its 95% interval over the pairs, the win rate
with its Wilson interval, each side's wins, gammons, backgammons and points, the
verdict, the code's commit and the time taken. A promotion copies it beside the
champion it promotes.

The reader is as strict as the model's: exact fields, exact types, finite numbers, and
a verdict, a number of pairs and a depth that agree with the rest. A report that has
been edited by hand to say it passed is refused (:class:`GatingReportError`).
"""

import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final, cast

from backgammon_ai.td import OPPONENTS, GatingSummary, Opponent
from backgammon_training.errors import GatingReportError

__all__ = [
    "GATING_FOLDER",
    "PLIES",
    "REPORT_FORMAT",
    "REPORT_VERSION",
    "Contender",
    "GatingReport",
    "next_number",
    "parse_report",
    "read_report",
    "report_json",
    "report_numbers",
    "report_path",
    "write_report",
]

GATING_FOLDER: Final = "gating"
"""The folder, inside a candidate's, where its gating reports are written."""

PLIES: Final = 0
"""The depth both sides play at: the TD bots' 0 plies of the ladder."""

REPORT_FORMAT: Final = "backgammon-gating-report"
"""What a gating report says it is."""

REPORT_VERSION: Final = 1
"""The version of the report's format."""

_PAIR: Final = 2
"""Duplicate dice pair the games."""

_MOST_POINTS: Final = 3
"""The most points a game is worth without the cube."""

_SLACK: Final = 1e-9
"""How far a mean may lie outside its own interval: the rounding of two sums."""

_SHA256: Final = re.compile(r"[0-9a-f]{64}")
"""A SHA-256 as :meth:`hashlib.hash.hexdigest` writes it."""

_REPORT_NAME: Final = re.compile(r"gate-(\d{4,})\.json")
"""The name of a report's file: ``gate-`` and its number, at least four digits."""

_FIELDS: Final = (
    "format",
    "format_version",
    "number",
    "opponent_kind",
    "plies",
    "games",
    "units",
    "seed",
    "points_per_game",
    "points_low",
    "points_high",
    "win_rate",
    "win_low",
    "win_high",
    "passed",
    "candidate",
    "opponent",
    "commit",
    "seconds",
    "finished",
)
"""The report's fields, in the order they are written."""

_CONTENDER_FIELDS: Final = (
    "name",
    "weights_sha256",
    "wins",
    "gammons",
    "backgammons",
    "points",
)
"""A contender's fields, in the order they are written."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Contender:
    """One side of a gate: who it is and what it won.

    :param name: The training run's id for a network, ``pubeval`` for PubEval.
    :param sha256: The SHA-256 of the network's weights file; ``None`` for PubEval.
    :param wins: The games it won.
    :param gammons: The games among them it won with a gammon.
    :param backgammons: The games among them it won with a backgammon.
    :param points: The points it won.
    :raises GatingReportError: If the gammons and backgammons exceed the wins.
    """

    name: str
    sha256: str | None
    wins: int
    gammons: int
    backgammons: int
    points: int

    def __post_init__(self) -> None:
        """Check that the levels of the wins fit in the wins."""
        if self.gammons + self.backgammons > self.wins:
            msg = (
                f"gammons and backgammons: {self.gammons} + {self.backgammons} cannot "
                f"exceed the wins, {self.wins}"
            )
            raise GatingReportError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class GatingReport:
    """The report of one gate: what was played, how it ended, and when.

    :param number: Which gate of its candidate this was: 1 or more.
    :param opponent_kind: ``pubeval``, or the ``champion`` that reigned.
    :param games: The games played, in duplicate-dice pairs: even, 2 or more.
    :param seed: The series' seed.
    :param points_per_game: The candidate's points per game.
    :param points_low: The lower end of its 95% interval over the pairs.
    :param points_high: The upper end.
    :param win_rate: The share of the games the candidate won.
    :param win_low: The lower end of its Wilson interval.
    :param win_high: The upper end.
    :param candidate: The candidate, with the SHA-256 of the file it would ship as.
    :param opponent: PubEval, or the champion with its hash.
    :param commit: The code's commit, ``-dirty`` if the tree had changes.
    :param seconds: How long the gate took.
    :param finished: When it ended: an ISO 8601 date and time, in UTC.
    :raises GatingReportError: If the fields contradict each other or a gate's limits.
    """

    number: int
    opponent_kind: Opponent
    games: int
    seed: int
    points_per_game: float
    points_low: float
    points_high: float
    win_rate: float
    win_low: float
    win_high: float
    candidate: Contender
    opponent: Contender
    commit: str
    seconds: float
    finished: str

    def __post_init__(self) -> None:
        """Check the games, the intervals, the two sides and the date."""
        if self.games < _PAIR or self.games % _PAIR:
            msg = f"games: an even number, 2 or more, not {self.games!r}"
            raise GatingReportError(msg)
        if abs(self.points_per_game) > _MOST_POINTS:
            msg = f"points_per_game: between -3 and 3, not {self.points_per_game!r}"
            raise GatingReportError(msg)
        for name, low, mean, high in (
            ("points", self.points_low, self.points_per_game, self.points_high),
            ("win", self.win_low, self.win_rate, self.win_high),
        ):
            if not low - _SLACK <= mean <= high + _SLACK:
                msg = (
                    f"{name}: the interval {low!r} to {high!r} does not hold the "
                    f"mean {mean!r}"
                )
                raise GatingReportError(msg)
        for name, rate in (
            ("win_low", self.win_low),
            ("win_rate", self.win_rate),
            ("win_high", self.win_high),
        ):
            if not 0 <= rate <= 1:
                msg = f"{name}: between 0 and 1, not {rate!r}"
                raise GatingReportError(msg)
        if (self.opponent_kind == "champion") != (self.opponent.sha256 is not None):
            msg = "opponent: a weights_sha256 for a champion, and null for PubEval"
            raise GatingReportError(msg)
        if self.candidate.sha256 is None:
            msg = "candidate: a network's weights_sha256, not null"
            raise GatingReportError(msg)
        if self.candidate.wins + self.opponent.wins != self.games:
            msg = (
                f"wins: {self.candidate.wins} and {self.opponent.wins} do not make "
                f"the {self.games} games"
            )
            raise GatingReportError(msg)
        try:
            datetime.fromisoformat(self.finished)
        except ValueError:
            msg = f"finished: an ISO 8601 date and time, not {self.finished!r}"
            raise GatingReportError(msg) from None

    @property
    def passed(self) -> bool:
        """Whether the gate was passed: the interval's lower end is above zero."""
        return self.points_low > 0

    @property
    def units(self) -> int:
        """The independent units the interval is taken over: the pairs of games."""
        return self.games // _PAIR

    def summary(self) -> GatingSummary:
        """Return the summary a champion's manifest carries.

        :return: The opponent, the games, the seed, the points, the win rate, the
            candidate's gammons and backgammons, and the commit.
        """
        return GatingSummary(
            opponent=self.opponent_kind,
            opponent_sha256=self.opponent.sha256,
            games=self.games,
            seed=self.seed,
            points_per_game=self.points_per_game,
            points_low=self.points_low,
            points_high=self.points_high,
            win_rate=self.win_rate,
            gammons=self.candidate.gammons,
            backgammons=self.candidate.backgammons,
            commit=self.commit,
        )


def report_path(folder: Path, number: int) -> Path:
    """Return the path of report ``number`` in a candidate's ``gating`` folder.

    :param folder: The ``gating`` folder.
    :param number: The report's number.

    >>> report_path(Path("gating"), 3)
    PosixPath('gating/gate-0003.json')
    """
    return folder / f"gate-{number:04d}.json"


def report_numbers(folder: Path) -> list[int]:
    """Return the numbers of the reports in ``folder``, in order.

    :param folder: A candidate's ``gating`` folder; it may not exist yet.
    :return: The numbers of the files named ``gate-NNNN.json``; other files are left
        out.
    """
    if not folder.is_dir():
        return []
    numbers = (
        int(found.group(1))
        for path in folder.iterdir()
        if (found := _REPORT_NAME.fullmatch(path.name))
    )
    return sorted(numbers)


def next_number(folder: Path) -> int:
    """Return the number the next report of ``folder`` takes: one more than the last."""
    return max(report_numbers(folder), default=0) + 1


def report_json(report: GatingReport) -> str:
    """Write ``report`` as JSON with two-space indents and a final newline.

    :param report: The report.
    :return: The text of the report's file; :func:`parse_report` reads it back.
    """
    document = {
        "format": REPORT_FORMAT,
        "format_version": REPORT_VERSION,
        "number": report.number,
        "opponent_kind": report.opponent_kind,
        "plies": PLIES,
        "games": report.games,
        "units": report.units,
        "seed": report.seed,
        "points_per_game": report.points_per_game,
        "points_low": report.points_low,
        "points_high": report.points_high,
        "win_rate": report.win_rate,
        "win_low": report.win_low,
        "win_high": report.win_high,
        "passed": report.passed,
        "candidate": _contender_json(report.candidate),
        "opponent": _contender_json(report.opponent),
        "commit": report.commit,
        "seconds": report.seconds,
        "finished": report.finished,
    }
    return json.dumps(document, indent=2, allow_nan=False) + "\n"


def parse_report(text: str) -> GatingReport:
    """Read a report from its JSON, refusing anything that breaks the format.

    :param text: The text of a report's file.
    :return: The report.
    :raises GatingReportError: If the text is not JSON, not a gating report of this
        version, lacks a field or has an extra one, a field is of the wrong type or out
        of its range, or the verdict, the pairs or the depth disagree with the rest.
    """
    try:
        document: object = json.loads(text)
    except ValueError as error:
        msg = f"not JSON: {error}"
        raise GatingReportError(msg) from error
    fields = _fields(document, "the report", _FIELDS, check=_header)
    candidate = _fields(fields["candidate"], "candidate", _CONTENDER_FIELDS)
    opponent = _fields(fields["opponent"], "opponent", _CONTENDER_FIELDS)
    try:
        report = GatingReport(
            number=_count("number", fields["number"], 1),
            opponent_kind=_opponent_kind(fields["opponent_kind"]),
            games=_count("games", fields["games"], _PAIR),
            seed=_count("seed", fields["seed"], 0),
            points_per_game=_number("points_per_game", fields["points_per_game"]),
            points_low=_number("points_low", fields["points_low"]),
            points_high=_number("points_high", fields["points_high"]),
            win_rate=_number("win_rate", fields["win_rate"]),
            win_low=_number("win_low", fields["win_low"]),
            win_high=_number("win_high", fields["win_high"]),
            candidate=_contender("candidate", candidate),
            opponent=_contender("opponent", opponent),
            commit=_text("commit", fields["commit"]),
            seconds=_number("seconds", fields["seconds"]),
            finished=_text("finished", fields["finished"]),
        )
    except GatingReportError as error:
        msg = f"the report: {error}"
        raise GatingReportError(msg) from error
    _check_derived(fields, report)
    return report


def read_report(path: Path) -> GatingReport:
    """Read the report in the file ``path``.

    :param path: A report's file.
    :return: The report.
    :raises GatingReportError: If the file cannot be read, or :func:`parse_report`
        refuses what it holds; the message names the file.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        msg = f"{path}: cannot read the report: {error}"
        raise GatingReportError(msg) from error
    try:
        return parse_report(text)
    except GatingReportError as error:
        msg = f"{path}: {error}"
        raise GatingReportError(msg) from error


def write_report(report: GatingReport, folder: Path) -> Path:
    """Write ``report`` into the candidate's ``gating`` folder, under its number.

    :param report: The report.
    :param folder: The ``gating`` folder, made if it does not exist.
    :return: The file written.
    """
    folder.mkdir(parents=True, exist_ok=True)
    path = report_path(folder, report.number)
    path.write_text(report_json(report), encoding="utf-8")
    return path


def _contender_json(side: Contender) -> dict[str, object]:
    """Return a contender as the report writes it."""
    return {
        "name": side.name,
        "weights_sha256": side.sha256,
        "wins": side.wins,
        "gammons": side.gammons,
        "backgammons": side.backgammons,
        "points": side.points,
    }


def _contender(where: str, fields: dict[str, object]) -> Contender:
    """Return the contender a report's object describes."""
    sha = fields["weights_sha256"]
    if sha is not None and not (isinstance(sha, str) and _SHA256.fullmatch(sha)):
        msg = (
            f"{where}: weights_sha256: 64 hexadecimal digits in lower case, not {sha!r}"
        )
        raise GatingReportError(msg)
    return Contender(
        name=_text(f"{where}: name", fields["name"]),
        sha256=sha,
        wins=_count(f"{where}: wins", fields["wins"], 0),
        gammons=_count(f"{where}: gammons", fields["gammons"], 0),
        backgammons=_count(f"{where}: backgammons", fields["backgammons"], 0),
        points=_count(f"{where}: points", fields["points"], 0),
    )


def _check_derived(fields: dict[str, object], report: GatingReport) -> None:
    """Check the fields a report states but its other fields decide."""
    plies = fields["plies"]
    if type(plies) is not int or plies != PLIES:
        msg = f"plies: {plies!r}: this code gates at {PLIES} plies only"
        raise GatingReportError(msg)
    units = fields["units"]
    if type(units) is not int or units != report.units:
        msg = f"units: {units!r}, but {report.games} games make {report.units}"
        raise GatingReportError(msg)
    if fields["passed"] is not report.passed:
        msg = (
            f"passed: {fields['passed']!r}, but the interval's lower end, "
            f"{report.points_low!r}, says {report.passed}"
        )
        raise GatingReportError(msg)


def _header(fields: dict[str, object]) -> None:
    """Check that ``fields`` are a gating report's of this version."""
    if fields.get("format") != REPORT_FORMAT:
        msg = (
            f"not a gating report: its format is {fields.get('format')!r}, not "
            f"{REPORT_FORMAT!r}"
        )
        raise GatingReportError(msg)
    version = fields.get("format_version")
    if type(version) is not int or version != REPORT_VERSION:
        msg = (
            f"format version {version!r}: this code reads version {REPORT_VERSION} only"
        )
        raise GatingReportError(msg)


def _fields(
    value: object,
    where: str,
    names: tuple[str, ...],
    *,
    check: Callable[[dict[str, object]], None] | None = None,
) -> dict[str, object]:
    """Return ``value`` as an object with exactly ``names`` as its fields."""
    if not isinstance(value, dict):
        msg = f"{where}: not a JSON object"
        raise GatingReportError(msg)
    fields = cast("dict[str, object]", value)
    if check is not None:
        check(fields)
    missing = [name for name in names if name not in fields]
    if missing:
        msg = f"{where}: missing {', '.join(missing)}"
        raise GatingReportError(msg)
    extra = sorted(set(fields) - set(names))
    if extra:
        msg = f"{where}: unexpected {', '.join(extra)}"
        raise GatingReportError(msg)
    return fields


def _count(name: str, value: object, minimum: int) -> int:
    """Return ``value``, if it is a whole number of at least ``minimum``."""
    if type(value) is not int or value < minimum:
        msg = f"{name}: a whole number, {minimum} or more, not {value!r}"
        raise GatingReportError(msg)
    return value


def _number(name: str, value: object) -> float:
    """Return ``value`` as a float, if it is a finite number."""
    if (
        isinstance(value, bool)
        or not isinstance(value, int | float)
        or not math.isfinite(value)
    ):
        msg = f"{name}: a finite number, not {value!r}"
        raise GatingReportError(msg)
    return float(value)


def _text(name: str, value: object) -> str:
    """Return ``value``, if it is a text of at least one character."""
    if not isinstance(value, str) or not value:
        msg = f"{name}: a text of at least one character, not {value!r}"
        raise GatingReportError(msg)
    return value


def _opponent_kind(value: object) -> Opponent:
    """Return ``value``, if it names an opponent a gate may play."""
    for kind in OPPONENTS:
        if value == kind:
            return kind
    msg = f"opponent_kind: 'pubeval' or 'champion', not {value!r}"
    raise GatingReportError(msg)
