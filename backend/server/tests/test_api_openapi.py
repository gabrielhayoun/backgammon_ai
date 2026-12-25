"""The OpenAPI document: the contract BG-25 exports and generates a client from (I007).

These tests pin what the TypeScript client generator relies on: the operations and their
ids, the statuses and their schemas, the cookie scheme, one schema per model, and
schemas that are exactly the protocol's, so that the WebSocket unions can join them.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from server_api import api_for
from server_bot_api import BotApiRig
from server_harness import Harness

import backgammon_server
from backgammon_protocol import (
    IDENTIFIER_PATTERN,
    MAX_CURSOR_LENGTH,
    MAX_HISTORY_PAGE,
    MAX_IDENTIFIER_LENGTH,
    MAX_REPLAY_PAGE,
    json_schemas,
)

type Document = dict[str, Any]

REF = "#/components/schemas/"

OPERATIONS = {
    ("/api/v1/health", "get"): "check_health",
    ("/api/v1/guest-sessions", "post"): "create_guest_session",
    ("/api/v1/me", "get"): "read_me",
    ("/api/v1/bots", "get"): "list_bots",
    ("/api/v1/matches", "post"): "start_match",
    ("/api/v1/matches/{match_id}", "get"): "load_match",
    ("/api/v1/me/matches", "get"): "list_my_matches",
    ("/api/v1/matches/{match_id}/replay", "get"): "replay_match",
}

RESPONSES = {
    ("/api/v1/health", "get"): {"200": "HealthResponse", "503": "ErrorResponse"},
    ("/api/v1/guest-sessions", "post"): {
        "200": "UserView",
        "201": "UserView",
        "403": "ErrorResponse",
        "429": "ErrorResponse",
    },
    ("/api/v1/me", "get"): {
        "200": "UserView",
        "401": "ErrorResponse",
        "429": "ErrorResponse",
    },
    ("/api/v1/bots", "get"): {"200": "BotCatalogue"},
    ("/api/v1/matches", "post"): {
        "201": "MatchSnapshot",
        "401": "ErrorResponse",
        "403": "ErrorResponse",
        "409": "ErrorResponse",
        "422": "ErrorResponse",
        "429": "ErrorResponse",
    },
    ("/api/v1/matches/{match_id}", "get"): {
        "200": "MatchSnapshot",
        "401": "ErrorResponse",
        "403": "ErrorResponse",
        "404": "ErrorResponse",
        "422": "ErrorResponse",
        "429": "ErrorResponse",
    },
    ("/api/v1/me/matches", "get"): {
        "200": "MatchHistory",
        "401": "ErrorResponse",
        "422": "ErrorResponse",
        "429": "ErrorResponse",
    },
    ("/api/v1/matches/{match_id}/replay", "get"): {
        "200": "MatchReplay",
        "401": "ErrorResponse",
        "403": "ErrorResponse",
        "404": "ErrorResponse",
        "422": "ErrorResponse",
        "429": "ErrorResponse",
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


def test_the_document_has_its_operations_with_stable_ids(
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
        "list_bots": ["catalogue"],
        "start_match": ["matches"],
        "load_match": ["matches"],
        "list_my_matches": ["history"],
        "replay_match": ["history"],
    }
    names = [tag["name"] for tag in document["tags"]]
    assert names == ["health", "sessions", "catalogue", "matches", "history"]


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


def test_the_history_pages_are_bounded_by_the_protocol_s_limits(
    document: Document,
) -> None:
    history = {
        parameter["name"]: parameter["schema"]
        for parameter in operation(document, "/api/v1/me/matches", "get")["parameters"]
    }
    replay = {
        parameter["name"]: parameter["schema"]
        for parameter in operation(
            document, "/api/v1/matches/{match_id}/replay", "get"
        )["parameters"]
    }

    assert (history["limit"]["minimum"], history["limit"]["maximum"]) == (
        1,
        MAX_HISTORY_PAGE,
    )
    assert history["limit"]["default"] == 20
    assert history["cursor"]["anyOf"][0]["maxLength"] == MAX_CURSOR_LENGTH
    assert (replay["limit"]["minimum"], replay["limit"]["maximum"]) == (
        1,
        MAX_REPLAY_PAGE,
    )
    assert (replay["after"]["minimum"], replay["after"]["default"]) == (0, 0)
    assert replay["limit"]["default"] == 250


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
        "list_bots": None,
        "start_match": SESSION,
        "load_match": SESSION,
        "list_my_matches": SESSION,
        "replay_match": SESSION,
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


# --------------------------------------------------------------------- the Bot API

BOT_OPERATIONS = {
    ("/api/v1/bot/me", "get"): "read_bot",
    ("/api/v1/bot/decisions", "get"): "wait_for_decisions",
    ("/api/v1/bot/matches", "post"): "start_bot_match",
    ("/api/v1/bot/matches", "get"): "list_bot_matches",
    ("/api/v1/bot/matches/{match_id}", "get"): "load_bot_match",
    ("/api/v1/bot/matches/{match_id}/detail", "get"): "read_bot_match",
    ("/api/v1/bot/matches/{match_id}/commands", "post"): "send_bot_command",
}

BOT_RESPONSES = {
    ("/api/v1/bot/me", "get"): {"200": "UserView", "401": "ErrorResponse"},
    ("/api/v1/bot/decisions", "get"): {"200": "BotDecisions", "429": "ErrorResponse"},
    ("/api/v1/bot/matches", "post"): {"201": "MatchSnapshot", "409": "ErrorResponse"},
    ("/api/v1/bot/matches", "get"): {
        "200": "BotMatches",
        "422": "ErrorResponse",
        "429": "ErrorResponse",
    },
    ("/api/v1/bot/matches/{match_id}", "get"): {
        "200": "MatchSnapshot",
        "404": "ErrorResponse",
    },
    ("/api/v1/bot/matches/{match_id}/detail", "get"): {
        "200": "BotMatchDetail",
        "404": "ErrorResponse",
    },
    ("/api/v1/bot/matches/{match_id}/commands", "post"): {
        "200": "BotAckMessage",
        "409": "ErrorResponse",
        "503": "ErrorResponse",
    },
}

BOT_TOKEN: list[dict[str, list[str]]] = [{"BotToken": []}]


@pytest.fixture(scope="module")
def bot_document() -> Document:
    return BotApiRig().app.openapi()


def test_the_bot_api_has_its_seven_operations_under_the_bots_tag(
    bot_document: Document,
) -> None:
    found = {
        (path, method): details["operationId"]
        for path, methods in bot_document["paths"].items()
        for method, details in methods.items()
        if path.startswith("/api/v1/bot/")
    }

    assert found == BOT_OPERATIONS
    for path, method in BOT_OPERATIONS:
        assert operation(bot_document, path, method)["tags"] == ["bots"]
    assert [tag["name"] for tag in bot_document["tags"]][-1] == "bots"


@pytest.mark.parametrize(("key", "statuses"), BOT_RESPONSES.items(), ids=str)
def test_each_bot_operation_answers_with_the_protocol_s_models(
    bot_document: Document, key: tuple[str, str], statuses: dict[str, str]
) -> None:
    responses = operation(bot_document, *key)["responses"]

    for status, model in statuses.items():
        content = responses[status]["content"]["application/json"]
        assert content["schema"] == {"$ref": f"{REF}{model}"}
    unauthorized = responses["401"]["content"]["application/json"]
    assert unauthorized["schema"] == {"$ref": f"{REF}ErrorResponse"}


def test_every_bot_operation_asks_for_a_bot_token_and_no_cookie(
    bot_document: Document,
) -> None:
    for path, method in BOT_OPERATIONS:
        assert operation(bot_document, path, method)["security"] == BOT_TOKEN
    scheme = bot_document["components"]["securitySchemes"]["BotToken"]
    assert (scheme["type"], scheme["scheme"]) == ("http", "bearer")


def test_a_command_is_a_command_message_and_a_start_a_bot_match_request(
    bot_document: Document,
) -> None:
    path = "/api/v1/bot/matches/{match_id}/commands"
    commands = operation(bot_document, path, "post")["requestBody"]["content"]
    starts = operation(bot_document, "/api/v1/bot/matches", "post")["requestBody"]

    assert commands["application/json"]["schema"] == {"$ref": f"{REF}CommandMessage"}
    assert starts["content"]["application/json"]["schema"] == {
        "$ref": f"{REF}BotMatchRequest"
    }


def test_a_poll_waits_at_most_thirty_seconds(bot_document: Document) -> None:
    (wait,) = operation(bot_document, "/api/v1/bot/decisions", "get")["parameters"]

    assert (wait["name"], wait["in"]) == ("wait", "query")
    assert (wait["schema"]["minimum"], wait["schema"]["maximum"]) == (0, 30)
    assert wait["schema"]["default"] == 0


def test_the_bot_document_s_schemas_are_the_protocol_s_and_resolve(
    bot_document: Document,
) -> None:
    schemas = bot_document["components"]["schemas"]
    protocol = json_schemas(ref_template=REF + "{model}")

    assert not set(schemas) - set(protocol)
    for name, schema in schemas.items():
        assert schema == protocol[name], name
    for reference in references(bot_document):
        assert reference.removeprefix(REF) in schemas, reference
    assert not {name for name in schemas if name.endswith(("-Input", "-Output"))}
    assert not set(schemas) & {"HTTPValidationError", "ValidationError"}
