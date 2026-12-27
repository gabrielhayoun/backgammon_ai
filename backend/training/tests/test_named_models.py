"""Gating and promoting variants: other encodings, two layers, a name (BG-87).

A variant is gated as it will ship, in float32 and on its own encoding, against PubEval
or head to head against any model; and promoted to ``models/<name>/`` on a report that
vouches for it, without ever writing the champion's folder (spec BG-87, Q008).
"""

import io
from pathlib import Path

import pytest
from gating_test_support import (
    GATING,
    SHA_B,
    shipped_digest,
    write_champion,
    write_model,
    write_report_for,
)

from backgammon_ai.td import (
    MANIFEST_FILE,
    REPORT_FILE,
    WEIGHTS_FILE,
    load_champion,
    load_model,
)
from backgammon_training.errors import (
    FailedGateError,
    ModelNameError,
    StaleReportError,
)
from backgammon_training.gating import run_gate
from backgammon_training.gating_cli import FAILED, promote_main
from backgammon_training.promotion import promote

EXPERT = {"encoding": "expert-v1", "hidden_units": 5}
DEEP = {"encoding": "expert-v1", "hidden_layers": (6, 3)}


def listing(folder: Path) -> list[str]:
    """Return the names in ``folder``, sorted; ``[]`` if it does not exist."""
    return sorted(path.name for path in folder.iterdir()) if folder.exists() else []


def snapshot(folder: Path) -> dict[str, bytes]:
    """Return every file of ``folder`` with its bytes."""
    return {path.name: path.read_bytes() for path in sorted(folder.iterdir())}


# ----------------------------------------------------------------- the gate


@pytest.mark.parametrize("shape", [EXPERT, DEEP], ids=["expert", "deep"])
def test_a_variant_is_gated_against_pubeval_on_its_own_encoding(
    tmp_path: Path, shape: dict[str, object]
) -> None:
    candidate = write_model(tmp_path / "variant", **shape)  # type: ignore[arg-type]

    report = run_gate(
        candidate, champion_folder=tmp_path / "none", opponent="pubeval", games=4
    )

    assert report.opponent_kind == "pubeval"
    assert report.games == 4
    assert report.candidate.sha256 == shipped_digest(candidate)


def test_a_variant_plays_any_model_head_to_head(tmp_path: Path) -> None:
    candidate = write_model(tmp_path / "variant", **DEEP)  # type: ignore[arg-type]
    rival = tmp_path / "rival"
    write_champion(rival, hidden_units=3)

    report = run_gate(
        candidate, champion_folder=rival, opponent="champion", games=4, seed=2
    )

    assert report.opponent_kind == "champion"
    assert report.opponent.name == "champion"


def test_two_variants_of_the_expert_encoding_meet_head_to_head(tmp_path: Path) -> None:
    candidate = write_model(tmp_path / "variant", seed=1, **EXPERT)  # type: ignore[arg-type]
    rival = tmp_path / "rival"
    write_model(
        rival,
        seed=2,
        dtype="float32",
        gating=GATING,
        **EXPERT,  # type: ignore[arg-type]
    )

    report = run_gate(candidate, champion_folder=rival, opponent="champion", games=4)

    assert report.games == 4


# ------------------------------------------------------------- the promotion


def test_a_variant_is_promoted_to_its_name_and_the_champion_is_left_alone(
    tmp_path: Path,
) -> None:
    candidate = write_model(tmp_path / "variant", **EXPERT)  # type: ignore[arg-type]
    report = write_report_for(candidate)
    champion = tmp_path / "champion"
    write_champion(champion)
    before = snapshot(champion)
    models = tmp_path / "models"

    promoted = promote(
        candidate, champion_folder=champion, name="td-expert-5", models_folder=models
    )

    assert snapshot(champion) == before
    assert listing(models) == ["td-expert-5"]
    assert listing(models / "td-expert-5") == sorted(
        [MANIFEST_FILE, REPORT_FILE, WEIGHTS_FILE]
    )
    loaded = load_champion(models / "td-expert-5")
    assert loaded.gating == report.summary() == promoted.gating
    assert (loaded.encoding, loaded.dtype) == ("expert-v1", "float32")


def test_a_deep_variant_is_promoted_as_format_3(tmp_path: Path) -> None:
    candidate = write_model(tmp_path / "variant", **DEEP)  # type: ignore[arg-type]
    write_report_for(candidate)
    models = tmp_path / "models"

    promote(
        candidate,
        champion_folder=tmp_path / "none",
        name="td-deep",
        models_folder=models,
    )

    loaded = load_model(models / "td-deep")
    assert loaded.network.layers == (6, 3)
    assert '"format_version": 3' in (models / "td-deep" / MANIFEST_FILE).read_text()


def test_a_report_against_pubeval_promotes_a_name_while_a_champion_reigns(
    tmp_path: Path,
) -> None:
    candidate = write_model(tmp_path / "variant", **EXPERT)  # type: ignore[arg-type]
    write_report_for(candidate, kind="pubeval")
    champion = tmp_path / "champion"
    write_champion(champion)

    promote(
        candidate,
        champion_folder=champion,
        name="td-mine",
        models_folder=tmp_path / "models",
    )

    assert (tmp_path / "models" / "td-mine" / WEIGHTS_FILE).is_file()


def test_a_report_against_the_champion_must_name_the_one_that_reigns(
    tmp_path: Path,
) -> None:
    candidate = write_model(tmp_path / "variant", **EXPERT)  # type: ignore[arg-type]
    champion = tmp_path / "champion"
    reigning = write_champion(champion)
    write_report_for(candidate, kind="champion", opponent_sha=reigning)
    models = tmp_path / "models"

    promote(candidate, champion_folder=champion, name="td-mine", models_folder=models)
    assert (models / "td-mine" / MANIFEST_FILE).is_file()

    write_report_for(candidate, number=2, kind="champion", opponent_sha=SHA_B)
    with pytest.raises(StaleReportError, match="reigns now"):
        promote(
            candidate,
            champion_folder=champion,
            name="td-other",
            models_folder=models,
        )
    assert listing(models) == ["td-mine"]


def test_a_failed_gate_promotes_no_name(tmp_path: Path) -> None:
    candidate = write_model(tmp_path / "variant", **EXPERT)  # type: ignore[arg-type]
    write_report_for(candidate, low=-0.1, mean=0.1, high=0.3)

    with pytest.raises(FailedGateError):
        promote(
            candidate,
            champion_folder=tmp_path / "none",
            name="td-mine",
            models_folder=tmp_path / "models",
        )

    assert listing(tmp_path / "models") == []


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("champion", "a model's name is td-"),
        ("Expert", "a model's name is td-"),
        ("td-x-1ply", "a model's name is td-"),
        ("td-raw-80", "the champion's alias"),
    ],
)
def test_a_name_that_is_not_a_model_name_is_refused_and_nothing_is_written(
    tmp_path: Path, name: str, message: str
) -> None:
    candidate = write_model(tmp_path / "variant", **EXPERT)  # type: ignore[arg-type]
    write_report_for(candidate)
    champion = tmp_path / "champion"
    write_champion(champion)
    before = snapshot(champion)

    with pytest.raises(ModelNameError, match=message):
        promote(
            candidate,
            champion_folder=champion,
            name=name,
            models_folder=tmp_path / "models",
        )

    assert snapshot(champion) == before
    assert listing(tmp_path / "models") == []


def test_a_planned_name_wants_its_planned_shape(tmp_path: Path) -> None:
    candidate = write_model(tmp_path / "variant", **EXPERT)  # type: ignore[arg-type]
    write_report_for(candidate)

    with pytest.raises(ModelNameError, match="td-expert-deep is a expert-v1 network"):
        promote(
            candidate,
            champion_folder=tmp_path / "none",
            name="td-expert-deep",
            models_folder=tmp_path / "models",
        )
    with pytest.raises(ModelNameError, match="td-raw-160 is a tesauro-196-v1 network"):
        promote(
            candidate,
            champion_folder=tmp_path / "none",
            name="td-raw-160",
            models_folder=tmp_path / "models",
        )


def test_a_candidate_cannot_be_promoted_over_itself(tmp_path: Path) -> None:
    models = tmp_path / "models"
    candidate = write_model(models / "td-mine", **EXPERT)  # type: ignore[arg-type]
    write_report_for(candidate)

    with pytest.raises(ModelNameError, match="already"):
        promote(
            candidate,
            champion_folder=tmp_path / "none",
            name="td-mine",
            models_folder=models,
        )


def test_the_planned_shapes_are_accepted(tmp_path: Path) -> None:
    models = tmp_path / "models"
    for name, shape in (
        ("td-raw-160", {"hidden_units": 160}),
        ("td-expert-80", {"encoding": "expert-v1", "hidden_units": 80}),
        ("td-expert-deep", {"encoding": "expert-v1", "hidden_layers": (128, 64)}),
    ):
        candidate = write_model(tmp_path / f"c-{name}", **shape)
        write_report_for(candidate)

        promote(
            candidate,
            champion_folder=tmp_path / "none",
            name=name,
            models_folder=models,
        )

    assert listing(models) == ["td-expert-80", "td-expert-deep", "td-raw-160"]


# ------------------------------------------------------------------- the command


def run_promote(*argv: str) -> tuple[int, str, str]:
    """Run ``backgammon-promote`` with ``argv``."""
    stdout, stderr = io.StringIO(), io.StringIO()
    status = promote_main(list(argv), stdout=stdout, stderr=stderr)
    return status, stdout.getvalue(), stderr.getvalue()


def test_the_command_promotes_a_named_model(tmp_path: Path) -> None:
    candidate = write_model(tmp_path / "variant", **EXPERT)  # type: ignore[arg-type]
    write_report_for(candidate)
    models = tmp_path / "models"

    status, output, errors = run_promote(
        str(candidate),
        "--champion",
        str(tmp_path / "champion"),
        "--name",
        "td-mine",
        "--models",
        str(models),
    )

    assert (status, errors) == (0, "")
    assert output.startswith("promoted 'candidate' to the model 'td-mine' in ")
    assert not (tmp_path / "champion").exists()
    assert (models / "td-mine" / MANIFEST_FILE).is_file()


def test_the_command_refuses_the_champions_alias(tmp_path: Path) -> None:
    candidate = write_model(tmp_path / "variant", **EXPERT)  # type: ignore[arg-type]
    write_report_for(candidate)

    status, _, errors = run_promote(
        str(candidate),
        "--champion",
        str(tmp_path / "champion"),
        "--name",
        "td-raw-80",
        "--models",
        str(tmp_path / "models"),
    )

    assert status == FAILED
    assert errors.startswith("backgammon-promote: refused: ")
    assert "alias" in errors
