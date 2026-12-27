"""The promotion: a candidate becomes the champion only on a report that vouches for it.

:func:`promote` copies a candidate into the champion's folder (spec BG-55, Q007, Q010),
and only if a gating report says it may. The report is the candidate's newest, in its
``gating`` folder, unless one is named. :func:`check_promotion` refuses, in this order,
and each refusal is an error of its own with its own message:

1. **foreign** (:class:`~backgammon_training.errors.ForeignReportError`): the report's
   candidate hash is not the SHA-256 of the ``weights.npz`` the candidate would ship as,
   float32. The candidate changed after it was gated, or the report is another
   model's: the gate is worthless if a different file can ride on it;
2. **failed** (:class:`~backgammon_training.errors.FailedGateError`): the lower end of
   the interval is not above zero. The verdict is recomputed from the numbers, not
   trusted from the file;
3. **short** (:class:`~backgammon_training.errors.ShortGateError`): fewer than 10,000
   games. A four-game gate is a test of the tools, not a gate;
4. **stale** (:class:`~backgammon_training.errors.StaleReportError`): the candidate's
   ``gating`` folder holds a newer report, or the report's opponent is not the one that
   reigns now: the champion whose hash it names, or PubEval when none reigns.

**A named promotion** (BG-87, Q008; ADR-019) writes the same three files into a folder
of the candidate's own name instead, ``models/<name>/``, and never touches the
champion's folder. The same checks run, with one difference: the opponent of a report
need not be the champion that reigns. A report against PubEval is good for any name; a
report against a champion must name the one that reigns now, as before. The name must
be a model's name (``td-`` and words), not the champion's alias ``td-raw-80``, and a
planned name wants the planned shape: ``td-expert-80`` is an ``expert-v1`` network of
80 hidden units.

A promotion writes three files into the champion's folder (or the named one):
``weights.npz`` (float32),
``manifest.json`` (format 2, with the report's summary) and ``gating-report.json`` (the
report). They are written into a scratch folder first and moved into place, the manifest
last, so that a failure leaves the old champion, or a folder whose manifest the loader
refuses: never a manifest that vouches for other weights.
"""

import tempfile
from dataclasses import replace
from pathlib import Path

from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.model_names import (
    CHAMPION_NAME,
    MODELS_FOLDER,
    check_model_name,
    model_folder,
    planned_variant,
)
from backgammon_ai.td import (
    CHAMPION_FOLDER,
    MANIFEST_FILE,
    REPORT_FILE,
    WEIGHTS_FILE,
    Model,
    has_champion,
    load_champion,
    load_model,
    save_model,
    weights_digest,
)
from backgammon_training.errors import (
    FailedGateError,
    ForeignReportError,
    GatingReportError,
    ModelNameError,
    ShortGateError,
    StaleReportError,
)
from backgammon_training.gating import GATE_GAMES
from backgammon_training.gating_report import (
    GATING_FOLDER,
    GatingReport,
    read_report,
    report_json,
    report_numbers,
    report_path,
)

__all__ = ["check_promotion", "promote"]


def check_promotion(  # noqa: PLR0913 - a report and what it is checked against
    report: GatingReport,
    *,
    path: Path,
    digest: str,
    newest: int,
    reigning: str | None,
    named: bool = False,
) -> None:
    """Check that ``report`` may promote a candidate, or refuse it.

    :param report: The gating report.
    :param path: Where the report was read, for the messages.
    :param digest: The SHA-256 of the ``weights.npz`` the candidate would ship as.
    :param newest: The number of the candidate's newest report.
    :param reigning: The SHA-256 of the champion that reigns, or ``None`` if none does.
    :param named: Whether the candidate is promoted to a name of its own: a report
        against PubEval is then good whether or not a champion reigns.
    :raises ForeignReportError: If the report's candidate is not ``digest``.
    :raises FailedGateError: If the lower end of the points interval is not above zero.
    :raises ShortGateError: If the gate played fewer than 10,000 games.
    :raises StaleReportError: If a newer report exists, or the report's opponent is not
        the one that reigns.
    """
    if report.candidate.sha256 != digest:
        msg = (
            f"{path}: foreign report: it was made for weights {report.candidate.sha256}"
            f", not for this candidate's {digest}: the candidate changed after it was "
            "gated, or the report belongs to another model"
        )
        raise ForeignReportError(msg)
    if not report.passed:
        msg = (
            f"{path}: failed gate: the candidate scored {report.points_per_game:+.3f} "
            f"points a game, and the lower end of its interval, "
            f"{report.points_low:+.3f}, is not above zero"
        )
        raise FailedGateError(msg)
    if report.games < GATE_GAMES:
        msg = (
            f"{path}: short gate: {report.games:,} games, fewer than the "
            f"{GATE_GAMES:,} a gate plays"
        )
        raise ShortGateError(msg)
    if report.number < newest:
        msg = (
            f"{path}: stale report: it is gate {report.number} of this candidate, and "
            f"gate {newest} was played since"
        )
        raise StaleReportError(msg)
    _check_opponent(report, path, reigning, named=named)


def promote(
    candidate_folder: Path,
    *,
    champion_folder: Path = CHAMPION_FOLDER,
    report: Path | None = None,
    name: str | None = None,
    models_folder: Path = MODELS_FOLDER,
) -> Model:
    """Make the candidate in ``candidate_folder`` the champion, if its report allows.

    With a ``name``, the candidate becomes the model of that name instead, in
    ``models_folder/<name>``; the champion's folder is read, to know which champion
    reigns, and never written.

    :param candidate_folder: A model's folder, usually a training run's; its newest
        gating report is the one in ``gating/``.
    :param champion_folder: The champion's folder; made if it does not exist (unless
        a name is given).
    :param report: The report to promote on, if not the candidate's newest.
    :param name: The name of the model to write, such as ``td-expert-80``; ``None`` to
        promote to the champion.
    :param models_folder: The folder of the named models: the committed one by default.
    :return: The new champion, or the new named model: the candidate in float32 with
        the report's summary.
    :raises ~backgammon_training.errors.ModelNameError: If the name is not a model's
        name, is the champion's alias, or does not fit the planned model of that name.
    :raises ~backgammon_training.errors.GatingReportError: If the candidate has no
        report, or the report cannot be read.
    :raises ~backgammon_training.errors.PromotionError: If the report is foreign,
        failed, short or stale; nothing is written.
    :raises ~backgammon_ai.td.ModelFileError: If the candidate's or the reigning
        champion's files cannot be loaded.
    """
    destination = (
        champion_folder
        if name is None
        else _named_folder(name, candidate_folder, models_folder)
    )
    candidate = load_model(candidate_folder)
    shipped = Model(
        candidate.network, candidate.provenance, "float32", encoding=candidate.encoding
    )
    if name is not None:
        _check_shape(name, shipped)
    digest = weights_digest(shipped)
    reports = candidate_folder / GATING_FOLDER
    numbers = report_numbers(reports)
    if report is None:
        if not numbers:
            msg = (
                f"{candidate_folder}: no gating report in {GATING_FOLDER}/: gate the "
                "candidate first (backgammon-gate)"
            )
            raise GatingReportError(msg)
        report = report_path(reports, numbers[-1])
    found = read_report(report)
    reigning = (
        weights_digest(load_champion(champion_folder))
        if has_champion(champion_folder)
        else None
    )
    check_promotion(
        found,
        path=report,
        digest=digest,
        newest=max([*numbers, found.number]),
        reigning=reigning,
        named=name is not None,
    )
    champion = replace(shipped, gating=found.summary())
    _write(champion, found, destination)
    return champion


def _named_folder(name: str, candidate_folder: Path, models_folder: Path) -> Path:
    """Return the folder of the model ``name``, or refuse a name that cannot be used."""
    try:
        check_model_name(name)
    except InvalidConfigurationError as error:
        raise ModelNameError(str(error)) from error
    if name == CHAMPION_NAME:
        msg = (
            f"{name} is the champion's alias: promote without --name to replace the "
            "champion, or choose another name"
        )
        raise ModelNameError(msg)
    folder = model_folder(name, models_folder)
    if folder.resolve() == candidate_folder.resolve():
        msg = f"{candidate_folder} is the folder of {name} already: nothing to promote"
        raise ModelNameError(msg)
    return folder


def _check_shape(name: str, model: Model) -> None:
    """Refuse a candidate that is not the shape of the planned model called ``name``."""
    planned = planned_variant(name)
    if planned is None:
        return
    shape = (model.encoding, model.network.layers)
    if shape != (planned.encoding, planned.hidden_layers):
        msg = (
            f"{name} is a {planned.encoding} network of hidden layers "
            f"{planned.hidden_layers}, but the candidate is a {model.encoding} "
            f"network of {model.network.layers}"
        )
        raise ModelNameError(msg)


def _check_opponent(
    report: GatingReport, path: Path, reigning: str | None, *, named: bool = False
) -> None:
    """Refuse a report whose opponent is not the one that reigns.

    A named model's report against PubEval is good whether or not a champion reigns.
    """
    if named and report.opponent_kind == "pubeval":
        return
    if reigning is None:
        if report.opponent_kind == "champion":
            msg = (
                f"{path}: stale report: it was gated against the champion "
                f"{report.opponent.sha256}, but no champion reigns: gate the "
                "candidate again against PubEval"
            )
            raise StaleReportError(msg)
    elif report.opponent.sha256 != reigning:
        against = (
            "PubEval"
            if report.opponent_kind == "pubeval"
            else f"the champion {report.opponent.sha256}"
        )
        msg = (
            f"{path}: stale report: it was gated against {against}, but the champion "
            f"{reigning} reigns now: gate the candidate again against it"
        )
        raise StaleReportError(msg)


def _write(champion: Model, report: GatingReport, folder: Path) -> None:
    """Write the champion's three files into ``folder``, the manifest last."""
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as scratch:
        save_model(champion, Path(scratch))
        (Path(scratch) / REPORT_FILE).write_text(report_json(report), encoding="utf-8")
        for name in (WEIGHTS_FILE, REPORT_FILE, MANIFEST_FILE):
            (Path(scratch) / name).replace(folder / name)
