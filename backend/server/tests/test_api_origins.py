"""Which pages may open a match's socket (spec BG-24, U005)."""

import pytest

from backgammon_server.api.origins import admits_origin
from backgammon_server.api.paths import MATCH_CHANNEL_PATH, match_channel_path

ALLOWED = frozenset({"http://localhost:3000", "https://play.example.com"})


@pytest.mark.parametrize(
    "origin", ["http://localhost:3000", "https://play.example.com"]
)
def test_a_page_of_an_allowed_origin_may_open_the_socket(origin: str) -> None:
    assert admits_origin(origin, ALLOWED)


@pytest.mark.parametrize(
    "origin",
    [
        "https://evil.example",
        "http://play.example.com",
        "https://play.example.com:8443",
        "HTTPS://PLAY.EXAMPLE.COM",
        "null",
        "",
    ],
)
def test_any_other_origin_is_refused(origin: str) -> None:
    assert not admits_origin(origin, ALLOWED)


def test_a_client_that_names_no_origin_is_not_a_browser_and_passes() -> None:
    assert admits_origin(None, ALLOWED)
    assert admits_origin(None, frozenset())


def test_an_empty_allowlist_refuses_every_browser() -> None:
    assert not admits_origin("http://localhost:3000", frozenset())


def test_the_match_channel_lives_under_ws_outside_the_rest_api() -> None:
    assert MATCH_CHANNEL_PATH == "/ws/matches/{match_id}"
    assert match_channel_path("m-1") == "/ws/matches/m-1"
