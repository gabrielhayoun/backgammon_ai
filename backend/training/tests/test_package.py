"""Packaging and public-API tests for :mod:`backgammon_training`."""

import tomllib
from importlib import import_module
from importlib.metadata import requires, version
from importlib.resources import files
from pathlib import Path
from typing import Final

import pytest

import backgammon_training
from backgammon_training import TrainingError
from backgammon_training.errors import (
    FailedGateError,
    ForeignReportError,
    GatingReportError,
    InvalidResultError,
    ModelNameError,
    RunFolderError,
    ShortGateError,
    StaleReportError,
    TrainingSettingsError,
    UnfinishedGameError,
)

MODULES: Final = [
    "campaign",
    "errors",
    "evaluation",
    "gating",
    "gating_report",
    "learner",
    "promotion",
    "selfplay",
    "settings",
    "targets",
    "weights",
]
"""The modules whose public names the package exports (the command's apart)."""

REPOSITORY: Final = Path(__file__).resolve().parents[3]
"""The repository's root: this file is ``backend/training/tests/test_package.py``."""


def test_exposes_the_installed_distribution_version() -> None:
    assert backgammon_training.__version__ == version("backgammon-training")


def test_ships_the_py_typed_marker_so_type_checkers_trust_it() -> None:
    assert files("backgammon_training").joinpath("py.typed").is_file()


def test_the_runtime_dependencies_are_the_engine_the_ai_package_and_numpy() -> None:
    required = requires("backgammon-training") or []

    assert sorted(required) == ["backgammon-ai", "backgammon-engine", "numpy==2.5.5"]


def test_the_package_exports_exactly_the_public_names_of_its_modules() -> None:
    public = {
        name
        for module in MODULES
        for name in import_module(f"backgammon_training.{module}").__all__
    }

    assert set(backgammon_training.__all__) == public


@pytest.mark.parametrize("name", backgammon_training.__all__)
def test_every_exported_name_is_importable(name: str) -> None:
    assert hasattr(backgammon_training, name)


@pytest.mark.parametrize(
    "error",
    [
        UnfinishedGameError,
        InvalidResultError,
        TrainingSettingsError,
        RunFolderError,
        GatingReportError,
        ForeignReportError,
        FailedGateError,
        ShortGateError,
        StaleReportError,
        ModelNameError,
    ],
)
def test_every_error_is_a_training_error(error: type[Exception]) -> None:
    assert issubclass(error, TrainingError)


def test_two_errors_are_value_errors_too() -> None:
    assert issubclass(TrainingSettingsError, ValueError)
    assert issubclass(InvalidResultError, ValueError)


def test_the_commands_are_registered_as_scripts() -> None:
    project = tomllib.loads(
        (REPOSITORY / "backend" / "training" / "pyproject.toml").read_text(
            encoding="utf-8"
        )
    )

    assert project["project"]["scripts"] == {
        "backgammon-train": "backgammon_training.cli:main",
        "backgammon-gate": "backgammon_training.gating_cli:gate_main",
        "backgammon-promote": "backgammon_training.gating_cli:promote_main",
    }


def test_the_server_image_installs_only_the_servers_dependency_closure() -> None:
    """The image installs ``--package backgammon-server`` from the lock; the training
    package is no dependency of it, and its sources stay out of the build context."""
    lock = tomllib.loads((REPOSITORY / "uv.lock").read_text(encoding="utf-8"))
    packages = {package["name"]: package for package in lock["package"]}

    def closure(name: str) -> set[str]:
        found = {name}
        for dependency in packages[name].get("dependencies", []):
            if dependency["name"] not in found:
                found |= closure(dependency["name"])
        return found

    assert "backgammon-training" in packages
    assert "backgammon-training" not in closure("backgammon-server")
    dockerfile = (REPOSITORY / "Dockerfile").read_text(encoding="utf-8")
    assert "--package backgammon-server" in dockerfile
    ignored = (REPOSITORY / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert "backend/training" in ignored  # its sources stay out of the build context
