"""The promotion: a candidate becomes the champion only on a report that vouches for it.

The reports are written by hand, so that a promotion is tested on a gate that passed
without playing 10,000 games. Every refusal is tested for its own message, and for what
it leaves behind: nothing.
"""

import hashlib
import json
import re
from pathlib import Path

import pytest
from gating_test_support import (
    GATING,
    SHA_A,
    SHA_B,
    make_report,
    shipped_digest,
    write_champion,
    write_model,
    write_report_for,
)

from backgammon_ai.td import (
    MANIFEST_FILE,
    REPORT_FILE,
    WEIGHTS_FILE,
    ModelFormatError,
    load_champion,
    load_model,
    weights_digest,
)
from backgammon_training import promotion
from backgammon_training.errors import (
    FailedGateError,
    ForeignReportError,
    GatingReportError,
    PromotionError,
    ShortGateError,
    StaleReportError,
    TrainingError,
)
from backgammon_training.gating_report import (
    GatingReport,
    read_report,
    report_json,
    report_path,
)
from backgammon_training.promotion import check_promotion, promote


def listing(folder: Path) -> list[str]:
    """Return the names in ``folder``, sorted; ``[]`` if it does not exist."""
    return sorted(path.name for path in folder.iterdir()) if folder.exists() else []


@pytest.fixture
def candidate(tmp_path: Path) -> Path:
    """Return a float64 candidate, as a training run leaves it."""
    return write_model(tmp_path / "candidate", seed=1, dtype="float64")


# ------------------------------------------------------ the first champion


def test_the_first_champion_is_promoted_on_a_passing_report_against_pubeval(
    candidate: Path, tmp_path: Path
) -> None:
    report = write_report_for(candidate)
    champion = tmp_path / "models" / "champion"

    promoted = promote(candidate, champion_folder=champion)

    assert listing(champion) == sorted([MANIFEST_FILE, REPORT_FILE, WEIGHTS_FILE])
    assert promoted.dtype == "float32"
    assert promoted.gating == report.summary()
    loaded = load_champion(champion)
    assert loaded.gating == report.summary()
    assert loaded.provenance == load_model(candidate).provenance
    assert (champion / REPORT_FILE).read_text(encoding="utf-8") == report_json(report)
    assert read_report(champion / REPORT_FILE) == report


def test_the_champions_weights_are_the_float32_file_the_report_names(
    candidate: Path, tmp_path: Path
) -> None:
    report = write_report_for(candidate)
    champion = tmp_path / "champion"

    promote(candidate, champion_folder=champion)

    written = (champion / WEIGHTS_FILE).read_bytes()
    assert hashlib.sha256(written).hexdigest() == report.candidate.sha256
    manifest = json.loads((champion / MANIFEST_FILE).read_text(encoding="utf-8"))
    assert manifest["weights_sha256"] == report.candidate.sha256
    assert manifest["format_version"] == 2
    assert manifest["dtype"] == "float32"
    assert manifest["gating"]["opponent"] == "pubeval"
    assert len(written) < 70_000


def test_a_candidate_that_is_already_float32_is_promoted_byte_for_byte(
    tmp_path: Path,
) -> None:
    candidate = write_model(tmp_path / "candidate", dtype="float32")
    write_report_for(candidate)
    champion = tmp_path / "champion"

    promote(candidate, champion_folder=champion)

    assert (champion / WEIGHTS_FILE).read_bytes() == (
        candidate / WEIGHTS_FILE
    ).read_bytes()


def test_a_promotion_leaves_no_scratch_folder_behind(
    candidate: Path, tmp_path: Path
) -> None:
    write_report_for(candidate)
    champion = tmp_path / "champion"

    promote(candidate, champion_folder=champion)

    assert not [path for path in champion.iterdir() if path.is_dir()]


# ------------------------------------------------------- a later champion


def test_a_candidate_replaces_the_reigning_champion_on_a_report_against_it(
    candidate: Path, tmp_path: Path
) -> None:
    champion = tmp_path / "champion"
    reigning = write_champion(champion, seed=2, run_id="old")
    write_report_for(candidate, kind="champion", opponent_sha=reigning)

    promoted = promote(candidate, champion_folder=champion)

    assert promoted.gating is not None
    assert (promoted.gating.opponent, promoted.gating.opponent_sha256) == (
        "champion",
        reigning,
    )
    assert load_champion(champion).provenance.run_id == "candidate"
    assert weights_digest(load_champion(champion)) != reigning


def test_a_report_outside_the_candidates_folder_promotes_when_it_is_named(
    candidate: Path, tmp_path: Path
) -> None:
    report = make_report(candidate_sha=shipped_digest(candidate))
    elsewhere = tmp_path / "elsewhere.json"
    elsewhere.write_text(report_json(report), encoding="utf-8")
    champion = tmp_path / "champion"

    promote(candidate, champion_folder=champion, report=elsewhere)

    assert read_report(champion / REPORT_FILE) == report


# ------------------------------------------------------------ the refusals


def refuse(
    candidate: Path, tmp_path: Path, error: type[PromotionError], message: str
) -> None:
    """Check that promoting the candidate is refused, and that nothing is written."""
    champion = tmp_path / "champion"
    with pytest.raises(error, match=message):
        promote(candidate, champion_folder=champion)
    assert not champion.exists()


def test_a_report_for_other_weights_is_a_foreign_report(
    candidate: Path, tmp_path: Path
) -> None:
    write_report_for(candidate, candidate_sha=SHA_A)

    refuse(candidate, tmp_path, ForeignReportError, f"foreign report: .*{SHA_A}")


def test_a_candidate_that_trained_on_after_its_gate_is_foreign(
    candidate: Path, tmp_path: Path
) -> None:
    write_report_for(candidate)
    write_model(candidate, seed=9, dtype="float64")

    refuse(candidate, tmp_path, ForeignReportError, "the candidate changed after")


@pytest.mark.parametrize(
    ("low", "mean", "high"),
    [(0.0, 0.1, 0.2), (-0.05, 0.1, 0.25), (-0.3, -0.2, -0.1)],
    ids=["at zero", "below zero", "a loss"],
)
def test_a_gate_that_did_not_beat_its_opponent_cannot_promote(
    candidate: Path, tmp_path: Path, low: float, mean: float, high: float
) -> None:
    write_report_for(candidate, low=low, mean=mean, high=high)

    message = (
        f"failed gate: the candidate scored {mean:+.3f} points a game, and the "
        f"lower end of its interval, {low:+.3f}, is not above zero"
    )
    refuse(candidate, tmp_path, FailedGateError, re.escape(message))


def test_a_gate_of_too_few_games_cannot_promote(
    candidate: Path, tmp_path: Path
) -> None:
    write_report_for(candidate, games=9_998)

    refuse(candidate, tmp_path, ShortGateError, "9,998 games, fewer than the 10,000")


def test_an_older_report_is_stale_when_a_newer_one_exists(
    candidate: Path, tmp_path: Path
) -> None:
    older = write_report_for(candidate, number=1)
    write_report_for(candidate, number=2, low=-0.1, mean=0.0, high=0.1)

    with pytest.raises(StaleReportError, match="gate 1 of this candidate, and gate 2"):
        promote(
            candidate,
            champion_folder=tmp_path / "champion",
            report=report_path(candidate / "gating", older.number),
        )
    with pytest.raises(FailedGateError, match="failed gate"):
        promote(candidate, champion_folder=tmp_path / "champion")
    assert not (tmp_path / "champion").exists()


def test_the_newest_report_is_the_one_promoted_when_none_is_named(
    candidate: Path, tmp_path: Path
) -> None:
    write_report_for(candidate, number=1, low=-0.1, mean=0.0, high=0.1)
    newest = write_report_for(candidate, number=2)

    promoted = promote(candidate, champion_folder=tmp_path / "champion")

    assert promoted.gating == newest.summary()


def test_a_report_against_pubeval_is_stale_once_a_champion_reigns(
    candidate: Path, tmp_path: Path
) -> None:
    champion = tmp_path / "champion"
    reigning = write_champion(champion)
    write_report_for(candidate)

    with pytest.raises(
        StaleReportError, match=f"against PubEval, but the champion {reigning} reigns"
    ):
        promote(candidate, champion_folder=champion)
    assert weights_digest(load_champion(champion)) == reigning


def test_a_report_against_another_champion_is_stale(
    candidate: Path, tmp_path: Path
) -> None:
    champion = tmp_path / "champion"
    reigning = write_champion(champion)
    write_report_for(candidate, kind="champion", opponent_sha=SHA_B)

    with pytest.raises(
        StaleReportError,
        match=f"against the champion {SHA_B}, but the champion {reigning} reigns",
    ):
        promote(candidate, champion_folder=champion)


def test_a_report_against_a_champion_is_stale_when_none_reigns(
    candidate: Path, tmp_path: Path
) -> None:
    write_report_for(candidate, kind="champion", opponent_sha=SHA_B)

    refuse(candidate, tmp_path, StaleReportError, "but no champion reigns")


def check(report: GatingReport, digest: str) -> None:
    """Check ``report`` as the second of two reports, with no champion reigning."""
    check_promotion(
        report, path=Path("report.json"), digest=digest, newest=2, reigning=None
    )


def test_the_refusals_come_in_order_foreign_failed_short_stale() -> None:
    foreign_and_failed = make_report(low=-0.1, mean=0.0, high=0.1, games=100)
    failed_and_short = make_report(low=-0.1, mean=0.0, high=0.1, games=100)
    short_and_stale = make_report(games=100, number=1)

    with pytest.raises(ForeignReportError):
        check(foreign_and_failed, SHA_B)
    with pytest.raises(FailedGateError):
        check(failed_and_short, SHA_A)
    with pytest.raises(ShortGateError):
        check(short_and_stale, SHA_A)
    with pytest.raises(StaleReportError):
        check(make_report(number=1), SHA_A)
    check(make_report(number=2), SHA_A)


def test_a_candidate_with_no_report_must_be_gated_first(
    candidate: Path, tmp_path: Path
) -> None:
    with pytest.raises(GatingReportError, match="no gating report in gating/"):
        promote(candidate, champion_folder=tmp_path / "champion")


def test_a_report_that_cannot_be_read_is_refused_with_its_name(
    candidate: Path, tmp_path: Path
) -> None:
    with pytest.raises(GatingReportError, match=r"nowhere\.json: cannot read"):
        promote(
            candidate,
            champion_folder=tmp_path / "champion",
            report=tmp_path / "nowhere.json",
        )


def test_a_candidate_that_is_no_model_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ModelFormatError, match=r"cannot read manifest\.json"):
        promote(tmp_path, champion_folder=tmp_path / "champion")


def test_a_champion_folder_that_is_no_champion_is_refused(
    candidate: Path, tmp_path: Path
) -> None:
    champion = write_model(tmp_path / "champion", dtype="float32")
    write_report_for(candidate)

    with pytest.raises(ModelFormatError, match="no gating summary"):
        promote(candidate, champion_folder=champion)


def test_every_refusal_is_a_promotion_error_and_a_training_error() -> None:
    for error in (
        ForeignReportError,
        FailedGateError,
        ShortGateError,
        StaleReportError,
    ):
        assert issubclass(error, PromotionError)
    assert issubclass(PromotionError, TrainingError)
    assert not issubclass(GatingReportError, PromotionError)


# ------------------------------------------------------------ a failed write


def test_a_write_that_fails_leaves_the_old_champion_and_no_scratch(
    candidate: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    champion = tmp_path / "champion"
    reigning = write_champion(champion)
    write_report_for(candidate, kind="champion", opponent_sha=reigning)

    def broken(*_arguments: object) -> str:
        message = "disk full"
        raise OSError(message)

    monkeypatch.setattr(promotion, "save_model", broken)

    with pytest.raises(OSError, match="disk full"):
        promote(candidate, champion_folder=champion)

    assert listing(champion) == [MANIFEST_FILE, WEIGHTS_FILE]
    assert weights_digest(load_champion(champion)) == reigning
    assert load_champion(champion).gating == GATING
