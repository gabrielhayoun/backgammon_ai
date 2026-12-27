"""Helpers of the gating tests: tiny models, a gating report written by hand.

Nothing here plays a full gate or trains a network: a model drawn from a seed stands in
for a candidate or a champion, and a report is built field by field, so that a
promotion can be tested on a report that passed without playing 10,000 games.
"""

from pathlib import Path
from typing import Final

from backgammon_ai.td import (
    Dtype,
    GatingSummary,
    Model,
    Provenance,
    get_encoding,
    load_model,
    random_network,
    save_model,
    weights_digest,
)
from backgammon_training.gating_report import Contender, GatingReport, write_report

SHA_A: Final = "a" * 64
"""A made-up SHA-256 for a report's candidate."""

SHA_B: Final = "b" * 64
"""Another."""

FINISHED: Final = "2026-12-25T12:00:00+00:00"
"""When the made-up reports were finished."""

GATING: Final = GatingSummary(
    opponent="pubeval",
    opponent_sha256=None,
    games=10_000,
    seed=0,
    points_per_game=0.3,
    points_low=0.2,
    points_high=0.4,
    win_rate=0.56,
    gammons=1_000,
    backgammons=30,
    commit="c0ffee",
)
"""What a made-up champion's manifest says of its gate."""


def write_model(  # noqa: PLR0913 (a model's few moving parts, by keyword)
    folder: Path,
    *,
    seed: int = 1,
    dtype: Dtype = "float64",
    run_id: str = "candidate",
    gating: GatingSummary | None = None,
    hidden_units: int = 4,
    hidden_layers: tuple[int, ...] | None = None,
    encoding: str = "tesauro-196-v1",
) -> Path:
    """Write a model of ``hidden_units`` units drawn from ``seed`` into ``folder``.

    ``hidden_layers`` replaces the units with one or two layers, and ``encoding`` is the
    one the network reads (BG-87).
    """
    provenance = Provenance(run_id, games=100, seed=seed, hyperparameters={"x": 1})
    network = random_network(
        seed,
        hidden_units=hidden_units,
        hidden_layers=hidden_layers,
        inputs=get_encoding(encoding).inputs,
    )
    model = Model(network, provenance, dtype, gating, encoding)
    save_model(model, folder)
    return folder


def write_champion(
    folder: Path, *, seed: int = 2, run_id: str = "champion", hidden_units: int = 4
) -> str:
    """Write a made-up champion into ``folder``, and return its weights' SHA-256."""
    write_model(
        folder,
        seed=seed,
        dtype="float32",
        run_id=run_id,
        gating=GATING,
        hidden_units=hidden_units,
    )
    return weights_digest(load_model(folder))


def shipped_digest(folder: Path) -> str:
    """Return the SHA-256 of the weights file the model in ``folder`` ships as."""
    model = load_model(folder)
    return weights_digest(
        Model(model.network, model.provenance, "float32", encoding=model.encoding)
    )


def make_report(  # noqa: PLR0913 (a report's few moving parts, by keyword)
    *,
    number: int = 1,
    kind: str = "pubeval",
    games: int = 10_000,
    low: float = 0.2,
    mean: float = 0.3,
    high: float = 0.4,
    candidate_sha: str = SHA_A,
    opponent_sha: str | None = None,
) -> GatingReport:
    """Build a report by hand: by default a gate against PubEval that passed."""
    wins = round(games * 0.56)
    return GatingReport(
        number=number,
        opponent_kind="champion" if kind == "champion" else "pubeval",
        games=games,
        seed=0,
        points_per_game=mean,
        points_low=low,
        points_high=high,
        win_rate=0.56,
        win_low=0.55,
        win_high=0.57,
        candidate=Contender(
            name="candidate",
            sha256=candidate_sha,
            wins=wins,
            gammons=min(1_000, wins // 2),
            backgammons=min(30, wins // 4),
            points=3_000,
        ),
        opponent=Contender(
            name="champion" if kind == "champion" else "pubeval",
            sha256=opponent_sha,
            wins=games - wins,
            gammons=min(900, (games - wins) // 2),
            backgammons=min(20, (games - wins) // 4),
            points=2_000,
        ),
        commit="c0ffee",
        seconds=300.0,
        finished=FINISHED,
    )


def write_report_for(
    candidate: Path, *, number: int = 1, **fields: object
) -> GatingReport:
    """Write a report for ``candidate`` into its ``gating`` folder, and return it.

    The report names the weights the candidate would ship as, unless ``candidate_sha``
    is given; the other ``fields`` are :func:`make_report`'s.
    """
    fields.setdefault("candidate_sha", shipped_digest(candidate))
    report = make_report(number=number, **fields)  # type: ignore[arg-type]
    write_report(report, candidate / "gating")
    return report
