"""Which pages may open a match's socket, and change things with a cookie (spec BG-24,
U005; BG-52, U006)."""

import logging

import pytest
from fastapi import Request
from server_builders import run_async

from backgammon_server.api.origins import (
    UNSAFE_METHODS,
    admits_origin,
    origin_dependency,
)
from backgammon_server.api.paths import MATCH_CHANNEL_PATH, match_channel_path
from backgammon_server.application import OriginNotAllowedError, PermissionDeniedError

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


# --------------------------------------------------------------------- unsafe requests


def a_request(method: str, origin: str | None) -> Request:
    headers = [] if origin is None else [(b"origin", origin.encode())]
    return Request({"type": "http", "method": method, "headers": headers})


def test_the_methods_that_change_something_are_the_unsafe_ones() -> None:
    assert {"POST", "PUT", "PATCH", "DELETE"} == UNSAFE_METHODS


@pytest.mark.parametrize("method", sorted(UNSAFE_METHODS))
@pytest.mark.parametrize("origin", ["https://evil.example", "null", ""])
@run_async
async def test_an_unsafe_request_from_a_page_that_is_not_allowed_is_refused(
    method: str, origin: str
) -> None:
    check = origin_dependency(ALLOWED)

    with pytest.raises(OriginNotAllowedError, match="BG_ALLOWED_ORIGINS"):
        await check(a_request(method, origin))


@pytest.mark.parametrize("method", sorted(UNSAFE_METHODS))
@pytest.mark.parametrize("origin", [*sorted(ALLOWED), None])
@run_async
async def test_an_unsafe_request_from_an_allowed_page_or_no_page_goes_on(
    method: str, origin: str | None
) -> None:
    await origin_dependency(ALLOWED)(a_request(method, origin))


@pytest.mark.parametrize("method", ["GET", "HEAD", "OPTIONS"])
@pytest.mark.parametrize("origin", ["https://evil.example", "null", None])
@run_async
async def test_a_safe_request_goes_on_whatever_its_origin(
    method: str, origin: str | None
) -> None:
    await origin_dependency(ALLOWED)(a_request(method, origin))


@run_async
async def test_the_allowlist_may_be_any_iterable_and_is_read_once() -> None:
    check = origin_dependency(origin for origin in sorted(ALLOWED))

    await check(a_request("POST", "http://localhost:3000"))
    await check(a_request("POST", "https://play.example.com"))


def test_a_refused_origin_is_a_permission_error_the_api_answers_403() -> None:
    assert issubclass(OriginNotAllowedError, PermissionDeniedError)


@run_async
async def test_the_refusal_names_the_setting_and_the_log_names_the_origin(
    caplog: pytest.LogCaptureFixture,
) -> None:
    check = origin_dependency(ALLOWED)

    with (
        caplog.at_level(logging.WARNING, logger="backgammon_server.api.origins"),
        pytest.raises(OriginNotAllowedError) as refused,
    ):
        await check(a_request("DELETE", "https://evil.example"))

    assert "evil.example" not in str(refused.value)
    (record,) = caplog.records
    assert "'https://evil.example'" in record.getMessage()
    assert "DELETE" in record.getMessage()
