"""Packaging smoke tests for :mod:`backgammon_engine`."""

from importlib.metadata import version
from importlib.resources import files

import backgammon_engine


def test_exposes_the_installed_distribution_version() -> None:
    assert backgammon_engine.__version__ == version("backgammon-engine")


def test_ships_the_py_typed_marker_so_type_checkers_trust_it() -> None:
    assert files("backgammon_engine").joinpath("py.typed").is_file()
