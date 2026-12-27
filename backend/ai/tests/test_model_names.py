"""The names of the committed TD models, and where each one lives (BG-87)."""

import subprocess
import sys
from pathlib import Path

import pytest

from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.model_names import (
    CHAMPION_FOLDER,
    CHAMPION_NAME,
    MODELS_FOLDER,
    PLANNED,
    bot_name,
    check_model_name,
    display_name,
    installed_models,
    model_folder,
    planned_variant,
)

EXPECTED = {
    "td-raw-80": ("tesauro-196-v1", (80,)),
    "td-raw-160": ("tesauro-196-v1", (160,)),
    "td-expert-80": ("expert-v1", (80,)),
    "td-expert-160": ("expert-v1", (160,)),
    "td-expert-deep": ("expert-v1", (128, 64)),
}


def test_the_five_planned_models_are_fixed() -> None:
    assert {v.name: (v.encoding, v.hidden_layers) for v in PLANNED} == EXPECTED
    assert next(v.name for v in PLANNED) == CHAMPION_NAME == "td-raw-80"


def test_the_champion_keeps_its_folder_and_its_alias_points_there() -> None:
    assert CHAMPION_FOLDER == MODELS_FOLDER / "champion"
    assert model_folder("td-raw-80") == CHAMPION_FOLDER
    assert model_folder("td-expert-80") == MODELS_FOLDER / "td-expert-80"
    assert model_folder("td-x", Path("elsewhere")) == Path("elsewhere/td-x")


@pytest.mark.parametrize("name", ["td-expert-80", "td-raw-160", "td-a", "td-mine-v2"])
def test_a_model_may_be_named_td_and_words(name: str) -> None:
    check_model_name(name)


@pytest.mark.parametrize(
    "name",
    [
        "champion",
        "expert-80",
        "td-",
        "td--x",
        "TD-x",
        "td-x_y",
        "td-x-1ply",
        "td-x-0ply",
        "td-x-2ply",
        "td-x-baseline",
        "../td-x",
        "",
    ],
)
def test_a_name_that_is_not_a_model_name_is_refused(name: str) -> None:
    with pytest.raises(InvalidConfigurationError, match="a model's name is td-"):
        check_model_name(name)
    with pytest.raises(InvalidConfigurationError):
        model_folder(name)


def test_installed_models_lists_the_planned_first_then_other_named_folders(
    tmp_path: Path,
) -> None:
    for name in ("td-zeta", "td-alpha", "td-expert-160", "td-raw-160"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "manifest.json").write_text("{}", encoding="utf-8")
    (tmp_path / "champion").mkdir()
    (tmp_path / "champion" / "manifest.json").write_text("{}", encoding="utf-8")
    (tmp_path / "td-empty").mkdir()  # no manifest: not a model
    (tmp_path / "td-bad-1ply").mkdir()
    (tmp_path / "td-bad-1ply" / "manifest.json").write_text("{}", encoding="utf-8")
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "manifest.json").write_text("{}", encoding="utf-8")
    (tmp_path / "ratings.json").write_text("{}", encoding="utf-8")

    assert installed_models(tmp_path) == (
        "td-raw-80",
        "td-raw-160",
        "td-expert-160",
        "td-alpha",
        "td-zeta",
    )


def test_no_folder_means_no_models(tmp_path: Path) -> None:
    assert installed_models(tmp_path / "missing") == ()
    assert installed_models(tmp_path) == ()


def test_the_committed_champion_is_installed_under_its_alias() -> None:
    assert installed_models()[0] == "td-raw-80"


@pytest.mark.parametrize(
    ("name", "plies", "shown"),
    [
        ("td-expert-80", 1, "TD Expert 80, 1-ply"),
        ("td-expert-deep", 0, "TD Expert Deep, 0-ply"),
        ("td-raw-160", None, "TD Raw 160"),
        ("td-mine-v2", 2, "TD Mine V2, 2-ply"),
    ],
)
def test_display_names(name: str, plies: int | None, shown: str) -> None:
    assert display_name(name, plies) == shown


def test_bot_names_and_planned_lookups() -> None:
    assert bot_name("td-expert-80", 1) == "td-expert-80-1ply"
    variant = planned_variant("td-expert-deep")
    assert variant is not None
    assert variant.hidden_layers == (128, 64)
    assert planned_variant("td-mine") is None


def test_the_module_does_not_import_numpy() -> None:
    code = (
        "import sys\nimport backgammon_ai.model_names\nprint('numpy' in sys.modules)\n"
    )
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )

    assert done.stdout.strip() == "False"
