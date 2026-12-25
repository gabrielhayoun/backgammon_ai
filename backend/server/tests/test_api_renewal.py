"""The middleware that writes the session cookie again when a session slid (BG-52).

It is tested on a bare ASGI app, apart from the API: what it appends, to which
responses, and what it leaves alone.
"""

from datetime import timedelta

from server_builders import run_async
from starlette.types import Message, Receive, Scope, Send

from backgammon_server.api.renewal import SessionRenewal
from backgammon_server.api.sessions import GRANT_STATE_KEY, SessionCookie
from backgammon_server.application import SessionGrant, SessionId

GRANT = SessionGrant(secret=SessionId("a-session-id"), max_age=timedelta(days=30))


class Recorder:
    """An ASGI app that answers 200 with a header, after setting what it is told to in
    the request's state; and the messages the server would receive."""

    def __init__(self, state: dict[str, object] | None) -> None:
        self._state = state
        self.sent: list[Message] = []
        self.scopes: list[str] = []

    async def app(self, scope: Scope, _receive: Receive, send: Send) -> None:
        self.scopes.append(scope["type"])
        if scope["type"] != "http":
            await send({"type": "websocket.accept"})
            return
        if self._state is not None:
            scope.setdefault("state", {}).update(self._state)
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"x-app", b"1")],
            }
        )
        await send({"type": "http.response.body", "body": b"ok"})

    async def send(self, message: Message) -> None:
        self.sent.append(message)

    async def receive(self) -> Message:
        return {"type": "http.request", "body": b""}


async def call(recorder: Recorder, scope_type: str = "http") -> list[Message]:
    middleware = SessionRenewal(recorder.app, cookie=SessionCookie(secure=True))
    await middleware(
        {"type": scope_type, "headers": []}, recorder.receive, recorder.send
    )
    return recorder.sent


def headers_of(message: Message) -> list[tuple[bytes, bytes]]:
    headers: list[tuple[bytes, bytes]] = message["headers"]
    return headers


@run_async
async def test_a_request_that_left_a_grant_gets_the_cookie_on_its_response() -> None:
    sent = await call(Recorder({GRANT_STATE_KEY: GRANT}))

    start, body = sent
    assert start["status"] == 200
    assert body == {"type": "http.response.body", "body": b"ok"}
    expected = SessionCookie(secure=True).header(GRANT).encode("latin-1")
    assert headers_of(start) == [(b"x-app", b"1"), (b"set-cookie", expected)]
    assert b"Max-Age=2592000" in expected


@run_async
async def test_a_request_without_a_grant_is_left_alone() -> None:
    sent = await call(Recorder(None))

    assert headers_of(sent[0]) == [(b"x-app", b"1")]


@run_async
async def test_a_state_that_holds_something_else_under_the_key_is_ignored() -> None:
    sent = await call(Recorder({GRANT_STATE_KEY: "not a grant"}))

    assert headers_of(sent[0]) == [(b"x-app", b"1")]


@run_async
async def test_a_websocket_goes_through_untouched() -> None:
    recorder = Recorder({GRANT_STATE_KEY: GRANT})

    sent = await call(recorder, scope_type="websocket")

    assert sent == [{"type": "websocket.accept"}]
    assert recorder.scopes == ["websocket"]
