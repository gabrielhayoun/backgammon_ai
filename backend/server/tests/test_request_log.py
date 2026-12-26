"""The request layer on its own (spec BG-73): ids, the request line, failures, sockets.

The scenarios over the whole app are in ``test_logs_scenarios.py``; these drive the ASGI
layer with small apps of their own, for the paths a real app does not reach: a failure
before any answer, a socket that fails before and after it closes, a scope that is not
HTTP.
"""

import asyncio
import logging

import pytest
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backgammon_server.api.request_log import (
    REQUEST_ID_HEADER,
    IdFactory,
    RequestLog,
    accepted_request_id,
    sequential_ids,
)
from backgammon_server.application.logs import Correlation, current

LOGGER = "backgammon_server.api.request_log"


@pytest.mark.parametrize(
    "value",
    [
        "0b1c7d2e-1111-4222-8333-444455556666",
        "01ARZ3NDEKTSV4RRFFQ69G5FAV",
        "abcd1234",
        "a" * 64,
        "req_1.2-3.abcd",
    ],
)
def test_a_well_formed_request_id_is_kept(value: str) -> None:
    assert accepted_request_id(value, sequential_ids()) == value


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "short",
        "a" * 65,
        "has a space 12345",
        "new\nline12345",
        "-startswithhyphen",
        ".startswithdot12",
        "semi;colon;12345",
        "unicode-\u00e9-12345",
        "<script>12345</script>",
    ],
)
def test_a_missing_or_malformed_request_id_is_replaced(value: str | None) -> None:
    new_id = sequential_ids()

    assert accepted_request_id(value, new_id) == "0000000000000001"
    assert accepted_request_id(value, new_id) == "0000000000000002"


def scope(kind: str, **more: object) -> Scope:
    """Return an ASGI scope of the kind, with the headers and the method a test sets."""
    return {"type": kind, "method": "GET", "headers": [], "state": {}, **more}


async def never_received() -> Message:
    """Receive nothing: the apps below never read."""
    raise AssertionError("nothing is received")


def run_layer(
    app: ASGIApp, the_scope: Scope, *, ids: IdFactory | None = None
) -> tuple[list[Message], BaseException | None]:
    """Run ``the_scope`` through the layer around ``app``; return what it sent and what
    it raised."""
    sent: list[Message] = []

    async def send(message: Message) -> None:
        sent.append(message)

    async def go() -> BaseException | None:
        layer = RequestLog(app, new_id=ids or sequential_ids())
        try:
            await layer(the_scope, never_received, send)
        except Exception as error:  # the test reads what escaped
            return error
        return None

    return sent, asyncio.run(go())


def test_a_scope_that_is_not_http_or_a_socket_passes_through_untouched() -> None:
    seen: list[Correlation] = []

    async def app(_scope: Scope, _receive: Receive, _send: Send) -> None:
        seen.append(current())

    sent, failure = run_layer(app, {"type": "lifespan"})

    assert (sent, failure) == ([], None)
    assert seen == [Correlation()]


def test_the_app_runs_inside_its_request_id_and_the_header_is_echoed() -> None:
    seen: list[Correlation] = []

    async def app(_scope: Scope, _receive: Receive, send: Send) -> None:
        seen.append(current())
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    sent, failure = run_layer(
        app, scope("http", headers=[(b"x-request-id", b"abcd-1234-efgh")])
    )

    assert failure is None
    assert seen == [Correlation(request_id="abcd-1234-efgh")]
    start = sent[0]
    assert (b"x-request-id", b"abcd-1234-efgh") in start["headers"]


def test_a_failure_before_any_answer_is_logged_and_left_to_the_server_to_answer(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def app(_scope: Scope, _receive: Receive, _send: Send) -> None:
        msg = "no answer"
        raise RuntimeError(msg)

    with caplog.at_level(logging.INFO, logger=LOGGER):
        sent, failure = run_layer(app, scope("http"))

    assert sent == []
    assert isinstance(failure, RuntimeError)
    events = [(r.levelno, getattr(r, "event", "")) for r in caplog.records]
    assert events == [(logging.ERROR, "http.failed"), (logging.WARNING, "http.request")]


def test_a_failure_after_the_answer_started_is_logged_once_and_not_raised_on(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def app(_scope: Scope, _receive: Receive, send: Send) -> None:
        await send({"type": "http.response.start", "status": 500, "headers": []})
        await send({"type": "http.response.body", "body": b"x"})
        msg = "after the answer"
        raise RuntimeError(msg)

    with caplog.at_level(logging.INFO, logger=LOGGER):
        sent, failure = run_layer(app, scope("http"))

    assert failure is None
    assert [m["type"] for m in sent] == ["http.response.start", "http.response.body"]
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1
    assert errors[0].exc_info is not None


def test_a_socket_gets_a_connection_id_for_the_whole_app() -> None:
    seen: list[Correlation] = []

    async def app(_scope: Scope, _receive: Receive, _send: Send) -> None:
        seen.append(current())

    run_layer(app, scope("websocket"), ids=sequential_ids())

    assert seen == [Correlation(connection_id="0000000000000001")]


def test_a_socket_that_fails_before_it_closed_is_logged_and_closed_with_1011(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def app(_scope: Scope, _receive: Receive, _send: Send) -> None:
        msg = "broken"
        raise RuntimeError(msg)

    with caplog.at_level(logging.ERROR, logger=LOGGER):
        sent, failure = run_layer(app, scope("websocket"))

    assert failure is None
    assert sent == [{"type": "websocket.close", "code": 1011}]
    (record,) = caplog.records
    assert getattr(record, "event", "") == "socket.failed"


def test_a_socket_that_fails_after_it_closed_is_logged_and_not_closed_twice(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def app(_scope: Scope, _receive: Receive, send: Send) -> None:
        await send({"type": "websocket.close", "code": 1000})
        msg = "late"
        raise RuntimeError(msg)

    with caplog.at_level(logging.ERROR, logger=LOGGER):
        sent, failure = run_layer(app, scope("websocket"))

    assert failure is None
    assert sent == [{"type": "websocket.close", "code": 1000}]
    assert len(caplog.records) == 1


def test_the_header_name_is_the_conventional_one() -> None:
    assert REQUEST_ID_HEADER == "X-Request-ID"
