"""The gate: a candidate network plays the champion, and the report says if it won.

"Only stronger networks ship" is a rule the tools enforce (spec BG-55; FR-305, US-33).
:func:`run_gate` plays a candidate against the reigning champion, or against PubEval
when none reigns or when asked, both at 0 plies, over 10,000 games in duplicate-dice
pairs (:data:`GATE_GAMES`), through the arena's series: the same games the arena plays
for the same bots and seed. It writes a
:class:`~backgammon_training.gating_report.GatingReport` into the candidate's
``gating`` folder, which :mod:`~backgammon_training.promotion` later checks before it
copies the candidate into the champion's folder.

**The decision rule** (:func:`passes`) is BG-47's: the gate is passed when the lower end
of the candidate's points-per-game 95% interval, taken over the pairs of games, is
above zero. The report records the verdict; promotion recomputes it from the numbers.

**The candidate is gated as it will ship.** A champion is stored in float32, and
rounding moves each weight by about 1e-8, which can change a play. The gate plays the
candidate's network rounded to float32, and the report names the SHA-256 of the
``weights.npz`` that float32 model would hold: the file promotion writes. Promotion
recomputes that hash from the candidate's folder, so a report can only promote the
weights it was made for.

**The seed.** The same candidate, opponent, games and seed give the same points, the
same interval and the same counts; only the time and the date differ between two
reports.
"""

import shutil
import subprocess
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, Literal

from backgammon_ai.arena import Summary, format_table
from backgammon_ai.td import (
    CHAMPION_FOLDER,
    Model,
    has_champion,
    load_champion,
    load_model,
    stored_network,
    weights_digest,
)
from backgammon_training.campaign import TimeSource
from backgammon_training.errors import TrainingSettingsError
from backgammon_training.evaluation import (
    evaluate_against_network,
    evaluate_against_pubeval,
)
from backgammon_training.gating_report import (
    GATING_FOLDER,
    PLIES,
    Contender,
    GatingReport,
    next_number,
    write_report,
)

__all__ = [
    "CHOICES",
    "GATE_GAMES",
    "UNKNOWN_COMMIT",
    "Choice",
    "current_commit",
    "format_gate",
    "passes",
    "run_gate",
]

type Choice = Literal["auto", "pubeval", "champion"]
"""Which opponent a gate plays: ``auto`` is the champion if one reigns, else PubEval."""

type Log = Callable[[str], None]

CHOICES: Final[tuple[Choice, ...]] = ("auto", "pubeval", "champion")
"""The values :func:`run_gate` takes for its opponent."""

GATE_GAMES: Final = 10_000
"""The games of a gate: the standard a promotion demands (spec BG-55, S001)."""

UNKNOWN_COMMIT: Final = "unknown"
"""The commit of a gate that could not ask git."""

_FEWEST_GAMES: Final = 4
"""A gate needs two pairs of games, for an interval."""

_GIT_TIMEOUT: Final = 30
"""Seconds git may take to name the commit."""


def passes(summary: Summary) -> bool:
    """Return whether a series passes the gate: the points' interval clears zero.

    :param summary: The series, from the candidate's side.
    :return: ``True`` if the lower end of the points-per-game interval is above zero;
        ``False`` if it is zero or below, or if the series had too few pairs for an
        interval.

    >>> from backgammon_ai.arena import Interval, Summary, Tally
    >>> none = Tally(wins=0, gammons=0, backgammons=0, points=0)
    >>> def series(low: float) -> Summary:
    ...     return Summary(
    ...         games=4,
    ...         units=2,
    ...         first=none,
    ...         second=none,
    ...         win_rate=0.5,
    ...         win_interval=Interval(low=0.1, high=0.9),
    ...         points_per_game=0.5,
    ...         points_interval=Interval(low=low, high=1.0),
    ...     )
    >>> passes(series(0.01)), passes(series(0.0)), passes(series(-0.01))
    (True, False, False)
    """
    interval = summary.points_interval
    return interval is not None and interval.low > 0


def current_commit(source: Path | None = None) -> str:
    """Return the commit of the code that runs, with ``-dirty`` if it has changes.

    :param source: A folder of the checkout; this package's own by default, so that the
        commit is the code's wherever the gate is run from.
    :return: The 40 hexadecimal digits of ``HEAD``, followed by ``-dirty`` if tracked
        files have changes, or :data:`UNKNOWN_COMMIT` without git or a repository.
    """
    git = shutil.which("git")
    if git is None:
        return UNKNOWN_COMMIT
    folder = Path(__file__).resolve().parent if source is None else source
    command = [git, "describe", "--always", "--dirty", "--abbrev=40", "--exclude=*"]
    try:
        done = subprocess.run(  # noqa: S603 (git, found on the path, fixed arguments)
            command,
            cwd=folder,
            capture_output=True,
            text=True,
            check=False,
            timeout=_GIT_TIMEOUT,
        )
    except (OSError, subprocess.SubprocessError):
        return UNKNOWN_COMMIT
    text = done.stdout.strip()
    return text if done.returncode == 0 and text else UNKNOWN_COMMIT


def run_gate(  # noqa: PLR0913 (a gate's parts, all keyword-only)
    candidate_folder: Path,
    *,
    champion_folder: Path = CHAMPION_FOLDER,
    opponent: Choice = "auto",
    games: int = GATE_GAMES,
    seed: int = 0,
    clock: TimeSource = time.perf_counter,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    commit: Callable[[], str] = current_commit,
    log: Log = lambda _line: None,
) -> GatingReport:
    """Play the gate for the candidate in ``candidate_folder``, and write its report.

    The candidate, rounded to float32 as it would ship, plays the opponent at 0 plies in
    duplicate-dice pairs. The report goes into ``candidate_folder/gating`` under the
    next number, whatever its verdict.

    :param candidate_folder: A model's folder, usually a training run's; the network may
        read any encoding and have one or two hidden layers (BG-87).
    :param champion_folder: The champion's folder, which may not hold one. It may be
        any model's folder, to play a variant head to head against another model; each
        network reads its own encoding.
    :param opponent: ``champion``, ``pubeval``, or ``auto``: the champion if the folder
        holds one, else PubEval.
    :param games: The games to play: even, 4 or more.
    :param seed: The series' seed; the same seed gives the same games.
    :param clock: Reads the time in seconds, to time the games.
    :param now: Reads the date and time, for the report.
    :param commit: Names the code's commit, for the report.
    :param log: Receives a line when the games start.
    :return: The report.
    :raises ~backgammon_training.errors.TrainingSettingsError: If the games are not
        even and 4 or more, the opponent is unknown, or ``champion`` is asked for and
        none reigns.
    :raises ~backgammon_ai.td.ModelFileError: If the candidate's or the champion's
        files cannot be loaded, or the champion's manifest is not of format 2.
    """
    if type(games) is not int or games < _FEWEST_GAMES or games % 2:
        msg = f"games: an even number, {_FEWEST_GAMES} or more, not {games!r}"
        raise TrainingSettingsError(msg)
    if opponent not in CHOICES:
        msg = f"opponent: one of {', '.join(CHOICES)}, not {opponent!r}"
        raise TrainingSettingsError(msg)
    loaded = load_model(candidate_folder)
    shipped = Model(
        loaded.network, loaded.provenance, "float32", encoding=loaded.encoding
    )
    digest = weights_digest(shipped)
    champion = _champion(champion_folder, opponent)
    name = "PubEval" if champion is None else repr(champion.provenance.run_id)
    log(
        f"gating {loaded.provenance.run_id!r} ({digest[:12]}) against {name}: "
        f"{games:,} games from seed {seed}, at {PLIES} plies"
    )
    started = clock()
    network = stored_network(shipped)
    if champion is None:
        summary = evaluate_against_pubeval(
            network, games=games, seed=seed, encoding=loaded.encoding
        )
    else:
        summary = evaluate_against_network(
            network,
            champion.network,
            games=games,
            seed=seed,
            encoding=loaded.encoding,
            opponent_encoding=champion.encoding,
        )
    seconds = clock() - started
    interval = summary.points_interval
    assert interval is not None  # noqa: S101 (a gate plays four games or more)
    folder = candidate_folder / GATING_FOLDER
    report = GatingReport(
        number=next_number(folder),
        opponent_kind="pubeval" if champion is None else "champion",
        games=summary.games,
        seed=seed,
        points_per_game=summary.points_per_game,
        points_low=interval.low,
        points_high=interval.high,
        win_rate=summary.win_rate,
        win_low=summary.win_interval.low,
        win_high=summary.win_interval.high,
        candidate=Contender(
            name=loaded.provenance.run_id,
            sha256=digest,
            wins=summary.first.wins,
            gammons=summary.first.gammons,
            backgammons=summary.first.backgammons,
            points=summary.first.points,
        ),
        opponent=Contender(
            name="pubeval" if champion is None else champion.provenance.run_id,
            sha256=None if champion is None else weights_digest(champion),
            wins=summary.second.wins,
            gammons=summary.second.gammons,
            backgammons=summary.second.backgammons,
            points=summary.second.points,
        ),
        commit=commit(),
        seconds=seconds,
        finished=now().astimezone(UTC).replace(microsecond=0).isoformat(),
    )
    write_report(report, folder)
    return report


def format_gate(report: GatingReport) -> str:
    """Write ``report`` as plain text, for people: the table, the interval, the verdict.

    :param report: The report.
    :return: The text, without a final newline.
    """
    name = report.candidate.name
    rival = (
        "PubEval"
        if report.opponent_kind == "pubeval"
        else f"the champion {report.opponent.name!r}"
    )
    table = format_table(
        [
            (
                "",
                "Wins",
                "Win rate",
                "95% interval",
                "Gammons",
                "Backgammons",
                "Points",
            ),
            _row(report.candidate, report.win_rate, report.win_low, report.win_high),
            _row(
                report.opponent,
                1 - report.win_rate,
                1 - report.win_high,
                1 - report.win_low,
            ),
        ],
        left={0, 3},
    )
    verdict = (
        "The gate is passed: the lower end of the interval, "
        f"{report.points_low:+.3f}, is above zero."
        if report.passed
        else "The gate is not passed: the lower end of the interval, "
        f"{report.points_low:+.3f}, is not above zero."
    )
    return "\n".join(
        [
            f"{name!r} against {rival}: {report.games:,} games from seed "
            f"{report.seed}, both at {PLIES} plies.",
            "Single money games without the cube; each pair of games has the same "
            "dice, with the sides swapped.",
            "",
            *table,
            "",
            f"Points per game for {name!r}: {report.points_per_game:+.3f}, 95% "
            f"interval {report.points_low:+.3f} to {report.points_high:+.3f} over "
            f"{report.units:,} pairs.",
            verdict,
            f"Gate {report.number}, code {report.commit}, {report.seconds:,.1f} "
            f"seconds, finished {report.finished}.",
        ]
    )


def _champion(folder: Path, choice: Choice) -> Model | None:
    """Return the champion to play, or ``None`` to play PubEval."""
    if choice == "pubeval":
        return None
    if has_champion(folder):
        return load_champion(folder)
    if choice == "champion":
        msg = f"opponent: champion, but {folder} holds no champion"
        raise TrainingSettingsError(msg)
    return None


def _row(side: Contender, rate: float, low: float, high: float) -> tuple[str, ...]:
    """Return one side's row of the table."""
    return (
        side.name,
        f"{side.wins:,}",
        f"{rate:.1%}",
        f"{low:.1%} to {high:.1%}",
        f"{side.gammons:,}",
        f"{side.backgammons:,}",
        f"{side.points:,}",
    )
