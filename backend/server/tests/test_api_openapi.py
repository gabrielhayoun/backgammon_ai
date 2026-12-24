"""The OpenAPI document: the contract BG-25 exports and generates a client from (I007).

These tests pin what the TypeScript client generator relies on: the operations and their
ids, the statuses and their schemas, the cookie scheme, one schema per model, and
schemas that are exactly the protocol's, so that the WebSocket unions can join them.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from server_api import api_for
from server_harness import Harness

import backgammon_server
from backgammon_protocol import IDENTIFIER_PATTERN, MAX_IDENTIFIER_LENGTH, json_schemas

type Document = dict[str, Any]

REF = "#/components/schemas/"

OPERATIONS = {
    ("/api/v1/health", "get"): "check_health",
    ("/api/v1/guest-sessions", "post"): "create_guest_session",
    ("/api/v1/me", "get"): "read_me",
    ("/api/v1/matches", "post"): "start_match",
    ("/api/v1/matches/{match_id}", "get"): "load_match",
}

RESPONSES = {
    ("/api/v1/health", "get"): {"200": "HealthResponse", "503": "ErrorResponse"},
    ("/api/v1/guest-sessions", "post"): {"200": "UserView", "201": "UserView"},
    ("/api/v1/me", "get"): {"200": "UserView", "401": "ErrorResponse"},
    ("/api/v1/matches", "post"): {
        "201": "MatchSnapshot",
        "401": "ErrorResponse",
        "403": "ErrorResponse",
        "422": "ErrorResponse",
    },
    ("/api/v1/matches/{match_id}", "get"): {
        "200": "MatchSnapshot",
        "401": "ErrorResponse",
        "403": "ErrorResponse",
        "404": "ErrorResponse",
        "422": "ErrorResponse",
    },
}

SESSION: list[dict[str, list[str]]] = [{"SessionCookie": []}]


@pytest.fixture(scope="module")
def document() -> Document:
    return api_for(Harness()).openapi()


def operation(document: Document, path: str, method: str) -> Document:
    found: Document = document["paths"][path][method]
    return found


def references(value: object) -> Iterator[str]:
    """Yield every ``$ref`` anywhere in a JSON value."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "$ref" and isinstance(item, str):
                yield item
            else:
                yield from references(item)
    elif isinstance(value, list):
        for item in value:
            yield from references(item)


def test_the_document_is_openapi_3_1_with_the_server_s_title_and_version(
    document: Document,
) -> None:
    assert document["openapi"].startswith("3.1.")
    assert document["info"]["title"] == "Backgammon AI"
    assert document["info"]["version"] == backgammon_server.__version__


def test_the_document_has_the_five_operations_with_stable_ids(
    document: Document,
) -> None:
    found = {
        (path, method): details["operationId"]
        for path, methods in document["paths"].items()
        for method, details in methods.items()
    }

    assert found == OPERATIONS


def test_each_operation_has_the_tag_of_its_resource(document: Document) -> None:
    tags = {
        operation_id: operation(document, path, method)["tags"]
        for (path, method), operation_id in OPERATIONS.items()
    }

    assert tags == {
        "check_health": ["health"],
        "create_guest_session": ["sessions"],
        "read_me": ["sessions"],
        "start_match": ["matches"],
        "load_match": ["matches"],
    }
    names = [tag["name"] for tag in document["tags"]]
    assert names == ["health", "sessions", "matches"]


@pytest.mark.parametrize(("key", "statuses"), RESPONSES.items(), ids=str)
def test_each_operation_answers_its_statuses_with_the_protocol_s_models(
    document: Document, key: tuple[str, str], statuses: dict[str, str]
) -> None:
    responses = operation(document, *key)["responses"]

    assert {
        status: response["content"]["application/json"]["schema"]["$ref"]
        for status, response in responses.items()
    } == {status: f"{REF}{model}" for status, model in statuses.items()}


def test_starting_a_match_takes_a_create_match_request_and_names_the_match(
    document: Document,
) -> None:
    start = operation(document, "/api/v1/matches", "post")

    assert start["requestBody"] == {
        "required": True,
        "content": {
            "application/json": {"schema": {"$ref": f"{REF}CreateMatchRequest"}}
        },
    }
    assert set(start["responses"]["201"]["headers"]) == {"Location"}


def test_a_match_id_is_an_identifier_of_the_protocol(document: Document) -> None:
    (parameter,) = operation(document, "/api/v1/matches/{match_id}", "get")[
        "parameters"
    ]

    assert (parameter["name"], parameter["in"], parameter["required"]) == (
        "match_id",
        "path",
        True,
    )
    assert parameter["schema"]["pattern"] == IDENTIFIER_PATTERN
    assert parameter["schema"]["minLength"] == 1
    assert parameter["schema"]["maxLength"] == MAX_IDENTIFIER_LENGTH


def test_the_session_cookie_is_the_only_security_scheme(document: Document) -> None:
    schemes = document["components"]["securitySchemes"]

    assert set(schemes) == {"SessionCookie"}
    assert {key: schemes["SessionCookie"][key] for key in ("type", "in", "name")} == {
        "type": "apiKey",
        "in": "cookie",
        "name": "bg_session",
    }


def test_each_operation_asks_for_the_session_it_needs(document: Document) -> None:
    security = {
        operation_id: operation(document, path, method).get("security")
        for (path, method), operation_id in OPERATIONS.items()
    }

    assert security == {
        "check_health": None,
        "create_guest_session": [*SESSION, {}],
        "read_me": SESSION,
        "start_match": SESSION,
        "load_match": SESSION,
    }


def test_every_model_has_one_schema_and_every_refusal_is_an_error_response(
    document: Document,
) -> None:
    names = set(document["components"]["schemas"])

    assert not {name for name in names if name.endswith(("-Input", "-Output"))}
    assert not names & {"HTTPValidationError", "ValidationError"}


def test_every_schema_is_the_protocol_s_own(document: Document) -> None:
    schemas = document["components"]["schemas"]
    protocol = json_schemas(ref_template=REF + "{model}")

    assert set(schemas) <= set(protocol)
    for name, schema in schemas.items():
        assert schema == protocol[name], name


def test_every_reference_resolves_to_a_schema(document: Document) -> None:
    schemas = document["components"]["schemas"]

    for reference in references(document):
        assert reference.startswith(REF)
        assert reference.removeprefix(REF) in schemas, reference
