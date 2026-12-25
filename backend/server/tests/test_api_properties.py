"""The boundary of starting a match, under Hypothesis (spec BG-23, I009).

Two properties of ``POST /api/v1/matches``:

- any valid ``CreateMatchRequest`` starts the match it asks for: its settings and its
  seats;
- any JSON body starts a match exactly when the protocol's own validation accepts it,
  and is refused with 422 ``INVALID_MESSAGE`` otherwise, or with 422 ``NOT_FOUND`` when
  it names an opponent that is no bot of the catalogue (BG-63): FastAPI validates bodies
  in Python mode, the protocol in JSON mode, and the two must agree.

Each example is a full request through the app, so the budget is a twentieth of the
active profile's examples, at least 25 (spec Q021); one client, signed in as a guest,
serves every example of the module.
"""

import json
from collections.abc import Iterator
from typing import Final

import pytest
from fastapi.testclient import TestClient
from hypothesis import event, given, settings
from hypothesis import strategies as st
from pydantic import ValidationError
from server_api import api_for, client_for
from server_harness import Harness

import backgammon_protocol as wire

EXAMPLES: Final = max(25, settings().max_examples // 20)
MATCHES: Final = "/api/v1/matches"
JSON: Final = {"content-type": "application/json"}

MATCH_FORMATS: Final = st.one_of(
    st.builds(
        wire.MatchToPoints,
        type=st.just("match"),
        length=st.integers(min_value=1, max_value=wire.MAX_MATCH_LENGTH),
    ),
    st.builds(wire.MoneySession, type=st.just("money"), jacoby=st.booleans()),
)
REQUESTS: Final = st.builds(
    wire.CreateMatchRequest,
    opponent=st.sampled_from(["random", "hot_seat", "bot-random"]),
    format=MATCH_FORMATS,
    difficulty=st.sampled_from([None, "easy", "medium", "hard"]),
)

SCALARS: Final = (
    st.none()
    | st.booleans()
    | st.integers(min_value=-2, max_value=70)
    | st.floats(allow_nan=False, allow_infinity=False)
    | st.text(max_size=8)
    | st.sampled_from(["random", "hot_seat", "nobody", "match", "money", "both"])
)
KEYS: Final = st.sampled_from(
    ["opponent", "format", "difficulty", "type", "length", "jacoby", "x"]
)
JSON_VALUES: Final = st.recursive(
    SCALARS,
    lambda children: (
        st.lists(children, max_size=3)
        | st.dictionaries(KEYS | st.text(max_size=4), children, max_size=4)
    ),
    max_leaves=10,
)
NEARLY_VALID: Final = st.fixed_dictionaries(
    {
        "opponent": st.sampled_from(["random", "hot_seat"]) | SCALARS,
        "difficulty": st.sampled_from(["easy", "medium", "hard"]) | SCALARS,
        "format": st.one_of(
            st.fixed_dictionaries(
                {"type": st.just("match"), "length": st.integers(0, 65) | SCALARS},
                optional={"x": SCALARS},
            ),
            st.fixed_dictionaries(
                {"type": st.just("money"), "jacoby": st.booleans() | SCALARS},
                optional={"x": SCALARS},
            ),
            st.fixed_dictionaries(
                {"type": SCALARS}, optional={"length": SCALARS, "jacoby": SCALARS}
            ),
        ),
    },
    optional={"side": SCALARS},
)
"""Bodies close to a valid request: one field off, or one too many."""

BODIES: Final = st.one_of(
    JSON_VALUES,
    NEARLY_VALID,
    REQUESTS.map(lambda request: json.loads(request.model_dump_json())),
)
"""Any JSON value, a nearly valid body, or a valid one: both outcomes come up often."""


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with client_for(api_for(Harness())) as client:
        client.post("/api/v1/guest-sessions")
        yield client


@settings(max_examples=EXAMPLES, deadline=None)
@given(body=REQUESTS)
def test_any_valid_request_starts_the_match_it_asks_for(
    client: TestClient, body: wire.CreateMatchRequest
) -> None:
    response = client.post(MATCHES, content=body.model_dump_json(), headers=JSON)

    assert response.status_code == 201
    snapshot = wire.MatchSnapshot.model_validate_json(response.text)
    asked = body.format
    rules = snapshot.state.settings
    played = (rules.length, rules.crawford, rules.jacoby)
    if isinstance(asked, wire.MatchToPoints):
        assert played == (asked.length, True, False)
    else:
        assert played == (None, False, asked.jacoby)
    seats = snapshot.seats
    if body.opponent == "hot_seat":
        assert seats.white == seats.black
    else:
        assert (seats.white.kind, seats.black.kind) == ("guest", "bot")
    assert (snapshot.seq, snapshot.state.phase) == (1, "game_over")


@settings(max_examples=EXAMPLES, deadline=None)
@given(body=BODIES)
def test_any_json_body_starts_a_match_or_is_refused_as_invalid(
    client: TestClient, body: object
) -> None:
    text = json.dumps(body)

    response = client.post(MATCHES, content=text, headers=JSON)

    try:
        wire.CreateMatchRequest.model_validate_json(text)
    except ValidationError:
        event("refused")
        assert response.status_code == 422
        assert response.json()["code"] == "INVALID_MESSAGE"
    else:
        asked = wire.CreateMatchRequest.model_validate_json(text).opponent
        if asked in {"random", "hot_seat", "bot-random"}:
            event("accepted")
            assert response.status_code == 201
        else:
            event("not a bot")
            assert response.status_code == 422
            assert response.json()["code"] == "NOT_FOUND"
