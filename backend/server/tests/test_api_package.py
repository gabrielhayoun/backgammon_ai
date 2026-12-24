"""The delivery layer's public names (spec BG-23, U006; spec BG-24, U002)."""

import pkgutil
from importlib import import_module

from backgammon_server import api

MODULES = [
    "app",
    "channels",
    "commands",
    "connection",
    "errors",
    "feed",
    "health",
    "identity",
    "matches",
    "origins",
    "paths",
    "sessions",
    "views",
]


def test_every_module_of_the_layer_is_known() -> None:
    assert {module.name for module in pkgutil.iter_modules(api.__path__)} == set(
        MODULES
    )


def test_the_layer_exports_exactly_the_public_names_of_its_modules() -> None:
    public = {
        name
        for module in MODULES
        for name in import_module(f"backgammon_server.api.{module}").__all__
    }

    assert set(api.__all__) == public
    assert len(api.__all__) == len(public)
    for name in api.__all__:
        assert hasattr(api, name), name
