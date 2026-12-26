"""The delivery layer's public names (spec BG-23, U006; BG-24, U002; BG-29, U001;
BG-50)."""

import pkgutil
from importlib import import_module

from backgammon_server import api

MODULES = [
    "app",
    "arena",
    "bearer",
    "bot_channels",
    "bot_connection",
    "bot_feed",
    "bots",
    "catalogue",
    "channels",
    "commands",
    "connection",
    "cursors",
    "errors",
    "feed",
    "health",
    "history",
    "identity",
    "limits",
    "matches",
    "metrics",
    "origins",
    "paths",
    "renewal",
    "request_log",
    "sessions",
    "spa",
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
