"""The committed champion: its folder, its loader and its files (BG-55).

The first part tests the loader on seeded models. The second part tests the champion
that is committed in the package (spec BG-55, S005 to S007): it loads, its hash agrees
with its manifest and with its gating report, it is small enough for the repository,
and it beats the Random bot. No test here trains or gates a full run: the gate's
10,000 games take minutes, and its report is the committed proof.
"""

import hashlib
import json
from pathlib import Path
from typing import Final

import pytest
from ai_test_td import SEEDED_GATING, write_seeded_model

import backgammon_ai
from backgammon_ai.arena import PolicySeat, Series, bot_source, play_series, summarize
from backgammon_ai.policies import RandomPolicy
from backgammon_ai.search import SearchPolicy
from backgammon_ai.td import (
    CHAMPION_FOLDER,
    MANIFEST_FILE,
    REPORT_FILE,
    WEIGHTS_FILE,
    ModelFormatError,
    TDEvaluator,
    has_champion,
    load_champion,
)

LARGE_FILE_LIMIT: Final = 500 * 1024
"""Bytes: the pre-commit hook refuses files larger than this."""

GATE_GAMES: Final = 10_000
"""The games of the gate the champion passed (spec BG-55, S001)."""

RANDOM_GAMES: Final = 200
"""The games the champion plays against the Random bot."""


# --------------------------------------------------------------- the loader


def test_the_champions_folder_is_in_the_package_next_to_its_code() -> None:
    package = Path(backgammon_ai.__file__).resolve().parent

    assert package / "models" / "champion" == CHAMPION_FOLDER
    assert REPORT_FILE == "gating-report.json"


def test_a_folder_has_a_champion_when_it_holds_a_manifest(tmp_path: Path) -> None:
    assert not has_champion(tmp_path)

    write_seeded_model(tmp_path / "champion", gating=SEEDED_GATING)

    assert has_champion(tmp_path / "champion")


def test_a_champion_loads_with_its_gating_summary(tmp_path: Path) -> None:
    folder = write_seeded_model(tmp_path, gating=SEEDED_GATING)

    model = load_champion(folder)

    assert model.dtype == "float32"
    assert model.gating == SEEDED_GATING


def test_a_model_that_has_passed_no_gate_is_not_a_champion(tmp_path: Path) -> None:
    folder = write_seeded_model(tmp_path)

    with pytest.raises(ModelFormatError, match="no gating summary"):
        load_champion(folder)


def test_a_folder_without_a_model_is_not_a_champion(tmp_path: Path) -> None:
    with pytest.raises(ModelFormatError, match=f"cannot read {MANIFEST_FILE}"):
        load_champion(tmp_path)


# ------------------------------------------------- the committed champion


def test_the_committed_champion_loads_and_has_passed_a_gate() -> None:
    model = load_champion()

    assert model.dtype == "float32"
    assert model.network.hidden_units == 80
    assert model.gating is not None
    assert model.gating.points_low > 0
    assert model.gating.games >= GATE_GAMES


def test_the_champions_hash_agrees_with_its_manifest_and_with_its_report() -> None:
    manifest = json.loads((CHAMPION_FOLDER / MANIFEST_FILE).read_text("utf-8"))
    report = json.loads((CHAMPION_FOLDER / REPORT_FILE).read_text("utf-8"))
    digest = hashlib.sha256((CHAMPION_FOLDER / WEIGHTS_FILE).read_bytes()).hexdigest()

    assert manifest["weights_sha256"] == digest
    assert report["candidate"]["weights_sha256"] == digest
    assert report["candidate"]["name"] == manifest["provenance"]["run_id"]


def test_the_manifests_summary_is_the_reports_numbers() -> None:
    manifest = json.loads((CHAMPION_FOLDER / MANIFEST_FILE).read_text("utf-8"))
    report = json.loads((CHAMPION_FOLDER / REPORT_FILE).read_text("utf-8"))

    assert report["passed"] is True
    assert manifest["gating"] == {
        "opponent": report["opponent_kind"],
        "opponent_sha256": report["opponent"]["weights_sha256"],
        "games": report["games"],
        "seed": report["seed"],
        "points_per_game": report["points_per_game"],
        "points_low": report["points_low"],
        "points_high": report["points_high"],
        "win_rate": report["win_rate"],
        "gammons": report["candidate"]["gammons"],
        "backgammons": report["candidate"]["backgammons"],
        "commit": report["commit"],
    }


def test_the_champion_is_about_65_kb_under_the_large_file_limit() -> None:
    sizes = [path.stat().st_size for path in CHAMPION_FOLDER.iterdir()]

    assert 64_000 < (CHAMPION_FOLDER / WEIGHTS_FILE).stat().st_size < 67_000
    assert max(sizes) < LARGE_FILE_LIMIT


def test_the_champion_beats_the_random_bot_over_200_games() -> None:
    network = load_champion().network
    series = Series(games=RANDOM_GAMES, seed=55, duplicate=True)
    champion = PolicySeat(SearchPolicy(TDEvaluator(network), plies=0))
    random = PolicySeat(RandomPolicy(bot_source(series.seed, 2)))

    summary = summarize(list(play_series(champion, random, series)), series)

    assert summary.games == RANDOM_GAMES
    assert summary.points_interval is not None
    assert summary.points_interval.low > 0
    assert summary.win_rate > 0.9
