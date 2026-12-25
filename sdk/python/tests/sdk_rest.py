"""An in-memory fake of the Bot API's REST routes, for the client's tests.

The tests import this module as ``sdk_rest``. A :class:`FakeRest` is a handler for
``httpx2.MockTransport``: the client's real requests reach it, and it answers what a
test scripted, in the shapes the server answers (a model's JSON, or an
:class:`~backgammon_protocol.ErrorResponse` with a status). It records every request, so
that a test can say what the client sent.
"""

import json
from collections.abc import Callable, Mapping
from typing import Final

import httpx2

from backgammon_protocol import WireModel

TOKEN: Final = "bgb_PLANTEDsecretPLANTEDsecretPLANTEDsecret000"  # noqa: S105
"""A token in the shape of the operator's, planted so that tests can search for it."""

BASE_URL: Final = "http://bots.test:8000"

type Answer = httpx2.Response | Callable[[httpx2.Request], httpx2.Response]


def answered(
    model: WireModel | None = None,
    *,
    status: int = 200,
    headers: Mapping[str, str] | None = None,
) -> httpx2.Response:
    """Return a response whose body is ``model``'s JSON, as the server writes it."""
    content = b"" if model is None else model.model_dump_json().encode()
    return httpx2.Response(
        status,
        content=content,
        headers={"content-type": "application/json", **(headers or {})},
    )


def refused(
    status: int,
    code: str,
    message: str = "no",
    *,
    headers: Mapping[str, str] | None = None,
) -> httpx2.Response:
    """Return a refusal as the server writes it: an ``ErrorResponse`` and a status."""
    body = json.dumps({"code": code, "message": message}).encode()
    return httpx2.Response(
        status,
        content=body,
        headers={"content-type": "application/json", **(headers or {})},
    )


class FakeRest:
    """The Bot API's REST routes, as far as a test scripts them.

    A request with no scripted answer fails the test: the client must not make calls the
    test did not expect.
    """

    def __init__(self) -> None:
        self.requests: list[httpx2.Request] = []
        self._routes: dict[tuple[str, str], list[Answer]] = {}

    def on(self, method: str, path: str, *answers: Answer) -> None:
        """Script the answers to a route: each call takes the next, the last repeats."""
        self._routes[(method, path)] = list(answers)

    def transport(self) -> httpx2.MockTransport:
        """Return the transport to build an ``httpx2`` client on."""
        return httpx2.MockTransport(self._handle)

    def client(self) -> httpx2.AsyncClient:
        """Return an ``httpx2`` client whose requests go to this fake."""
        return httpx2.AsyncClient(transport=self.transport())

    def calls(self, method: str, path: str) -> list[httpx2.Request]:
        """Return the recorded requests to a route."""
        return [
            request
            for request in self.requests
            if request.method == method and request.url.path == path
        ]

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        """Answer a request from the script, and record it."""
        self.requests.append(request)
        answers = self._routes.get((request.method, request.url.path))
        if answers is None:
            msg = f"unexpected request: {request.method} {request.url.path}"
            raise AssertionError(msg)
        answer = answers.pop(0) if len(answers) > 1 else answers[0]
        return answer(request) if callable(answer) else answer
