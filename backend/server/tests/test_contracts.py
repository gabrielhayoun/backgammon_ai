"""The exported wire contract: ``contracts/openapi.json`` (spec BG-25, U001 to I002).

``export-contracts`` writes the REST document of the served app with every schema of
the wire protocol added to its components, as canonical text, from which the
TypeScript client is generated (ADR-006).
"""

import copy
import multiprocessing
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from pydantic import JsonValue

from backgammon_protocol import json_schemas
from backgammon_server.contracts import (
    SCHEMA_REF_TEMPLATE,
    ContractError,
    contract_document,
    main,
    openapi_document,
    render_document,
)
from backgammon_server.main import create_app

REF = "#/components/schemas/"

OPERATION_IDS = {
    "check_health",
    "create_guest_session",
    "read_me",
    "list_bots",
    "start_match",
    "load_match",
    "list_my_matches",
    "replay_match",
    "read_bot",
    "wait_for_decisions",
    "start_bot_match",
    "load_bot_match",
    "send_bot_command",
    "list_bot_matches",
    "read_bot_match",
    "start_exhibition",
    "list_exhibitions",
}
"""The operations, whose ids name the generated client's functions (BG-23, BG-44, the
Bot API's, BG-50 and BG-60, and the arena's, BG-67)."""

UNIONS = ("ClientMessage", "ServerMessage", "WatcherMessage")
"""The WebSocket unions, which only the exported document holds."""

REST: dict[str, JsonValue] = {
    "openapi": "3.1.0",
    "info": {"title": "Backgammon AI", "version": "0.1.0"},
    "paths": {"/api/v1/health": {"get": {"operationId": "check_health"}}},
    "components": {
        "schemas": {"Side": {"enum": ["white", "black"], "type": "string"}},
        "securitySchemes": {"SessionCookie": {"type": "apiKey", "in": "cookie"}},
    },
}
"""A small REST document: one operation, one schema, the cookie scheme."""

SCHEMAS: dict[str, JsonValue] = {
    "Side": {"enum": ["white", "black"], "type": "string"},
    "ClientMessage": {"oneOf": [{"$ref": f"{REF}HelloMessage"}]},
    "HelloMessage": {"properties": {"type": {"const": "hello"}}, "type": "object"},
}
"""Protocol schemas: one the REST document has, and a union with its member."""


def schemas_of(document: dict[str, JsonValue]) -> dict[str, JsonValue]:
    components = document["components"]
    assert isinstance(components, dict)
    schemas = components["schemas"]
    assert isinstance(schemas, dict)
    return schemas


def test_the_protocol_s_schemas_join_the_rest_document_s_components() -> None:
    document = contract_document(REST, SCHEMAS)

    assert schemas_of(document) == SCHEMAS


def test_everything_else_in_the_rest_document_is_kept() -> None:
    document = contract_document(REST, SCHEMAS)

    assert {key: value for key, value in document.items() if key != "components"} == {
        key: value for key, value in REST.items() if key != "components"
    }
    components = document["components"]
    assert isinstance(components, dict)
    assert components["securitySchemes"] == {
        "SessionCookie": {"type": "apiKey", "in": "cookie"}
    }


def test_neither_argument_is_changed() -> None:
    rest, schemas = copy.deepcopy(REST), copy.deepcopy(SCHEMAS)

    contract_document(rest, schemas)

    assert (rest, schemas) == (REST, SCHEMAS)


def test_a_schema_both_define_the_same_way_appears_once_unchanged() -> None:
    document = contract_document(REST, {"Side": SCHEMAS["Side"]})

    assert schemas_of(document) == {"Side": SCHEMAS["Side"]}


def test_a_schema_defined_differently_is_a_contract_error_naming_it() -> None:
    other_side: dict[str, JsonValue] = {"enum": ["red", "black"], "type": "string"}

    with pytest.raises(ContractError, match="schema Side differently"):
        contract_document(REST, {"Side": other_side})


@pytest.mark.parametrize(
    "rest",
    [
        {"openapi": "3.1.0", "paths": {}},
        {"openapi": "3.1.0", "paths": {}, "components": {}},
    ],
    ids=["no components", "no schemas"],
)
def test_missing_components_or_schemas_are_created(
    rest: dict[str, JsonValue],
) -> None:
    document = contract_document(rest, SCHEMAS)

    assert schemas_of(document) == SCHEMAS


@pytest.mark.parametrize(
    ("rest", "field"),
    [
        ({"components": []}, "components"),
        ({"components": {"schemas": "none"}}, "components.schemas"),
    ],
)
def test_components_or_schemas_that_are_not_objects_are_contract_errors(
    rest: dict[str, JsonValue], field: str
) -> None:
    with pytest.raises(ContractError, match=f"{field} is not an object"):
        contract_document(rest, SCHEMAS)


def test_the_text_sorts_keys_at_every_level_and_indents_by_two_spaces() -> None:
    text = render_document({"b": {"z": 1, "a": [{"y": 2, "x": 3}]}, "a": None})

    assert text == (
        "{\n"
        '  "a": null,\n'
        '  "b": {\n'
        '    "a": [\n'
        "      {\n"
        '        "x": 3,\n'
        '        "y": 2\n'
        "      }\n"
        "    ],\n"
        '    "z": 1\n'
        "  }\n"
        "}\n"
    )


def test_the_text_keeps_non_ascii_characters_and_ends_with_one_newline() -> None:
    text = render_document({"description": "Le dé à jouer"})

    assert text == '{\n  "description": "Le dé à jouer"\n}\n'
    assert not text.endswith("\n\n")


# The real document (I001) ------------------------------------------------------------


@pytest.fixture(scope="module")
def document() -> dict[str, JsonValue]:
    return openapi_document()


@pytest.fixture(scope="module")
def served() -> dict[str, Any]:
    return create_app(environ={"BG_ENV": "development"}).openapi()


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


def test_the_document_is_the_served_one_but_for_its_schemas(
    document: dict[str, JsonValue], served: dict[str, Any]
) -> None:
    assert document["openapi"] == "3.1.0"
    assert {key: value for key, value in document.items() if key != "components"} == {
        key: value for key, value in served.items() if key != "components"
    }
    components = document["components"]
    assert isinstance(components, dict)
    assert components["securitySchemes"] == served["components"]["securitySchemes"]


def test_the_document_has_bg_23_s_operations(document: dict[str, JsonValue]) -> None:
    paths = document["paths"]
    assert isinstance(paths, dict)

    assert {
        operation["operationId"]
        for item in paths.values()
        if isinstance(item, dict)
        for operation in item.values()
        if isinstance(operation, dict)
    } == OPERATION_IDS


def test_the_document_holds_every_protocol_schema_and_keeps_the_rest_ones(
    document: dict[str, JsonValue], served: dict[str, Any]
) -> None:
    schemas = schemas_of(document)

    assert schemas == json_schemas(ref_template=SCHEMA_REF_TEMPLATE)
    for name, schema in served["components"]["schemas"].items():
        assert schemas[name] == schema, name


@pytest.mark.parametrize("union", UNIONS)
def test_the_websocket_unions_join_the_document_discriminated_on_type(
    document: dict[str, JsonValue], served: dict[str, Any], union: str
) -> None:
    schema = schemas_of(document)[union]
    assert isinstance(schema, dict)
    discriminator = schema["discriminator"]
    assert isinstance(discriminator, dict)

    assert discriminator["propertyName"] == "type"
    assert union not in served["components"]["schemas"]


def test_the_match_events_union_is_in_both_documents_since_the_replay_returns_them(
    document: dict[str, JsonValue], served: dict[str, Any]
) -> None:
    schema = schemas_of(document)["MatchEvent"]

    assert schema == served["components"]["schemas"]["MatchEvent"]
    assert isinstance(schema, dict)
    discriminator = schema["discriminator"]
    assert isinstance(discriminator, dict)
    assert discriminator["propertyName"] == "type"


def test_every_reference_resolves_to_a_schema(document: dict[str, JsonValue]) -> None:
    schemas = schemas_of(document)

    for reference in references(document):
        assert reference.startswith(REF)
        assert reference.removeprefix(REF) in schemas, reference


# The command, in this process (I002) -----------------------------------------------


def test_the_command_writes_the_canonical_document(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "openapi.json"

    status = main([str(path)])

    assert status == 0
    assert path.read_text(encoding="utf-8") == render_document(openapi_document())
    schema_count = len(json_schemas(ref_template=SCHEMA_REF_TEMPLATE))
    assert capsys.readouterr().out == (
        f"Wrote {path}: 15 paths, {schema_count} schemas.\n"
    )


def test_exporting_twice_writes_the_same_bytes(tmp_path: Path) -> None:
    first, second = tmp_path / "first.json", tmp_path / "second.json"

    main([str(first)])
    main([str(second)])

    assert first.read_bytes() == second.read_bytes()
    assert first.read_bytes().endswith(b"}\n")
    assert b"\r" not in first.read_bytes()


def test_by_default_the_command_writes_contracts_openapi_json_here(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "contracts").mkdir()
    monkeypatch.chdir(tmp_path)

    main([])

    written = tmp_path / "contracts" / "openapi.json"
    assert written.read_text(encoding="utf-8") == render_document(openapi_document())


def test_a_missing_folder_is_refused_and_nothing_is_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "missing" / "openapi.json"

    with pytest.raises(SystemExit) as stopped:
        main([str(path)])

    assert stopped.value.code == 2
    error = capsys.readouterr().err
    assert f"no folder {path.parent}" in error
    assert "repository root" in error
    assert not path.parent.exists()


def test_bg_variables_change_nothing_even_invalid_ones(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BG_ENV", "staging")
    monkeypatch.setenv("BG_COOKIE_SECURE", "maybe")
    path = tmp_path / "openapi.json"

    main([str(path)])

    assert path.read_text(encoding="utf-8") == render_document(openapi_document())


def test_the_command_leaves_no_child_process(tmp_path: Path) -> None:
    main([str(tmp_path / "openapi.json")])

    assert multiprocessing.active_children() == []


# The installed command, in fresh processes (I003) -------------------------------------

COMMAND = Path(sys.executable).with_name("export-contracts")
"""The console script ``uv sync`` installs beside the interpreter."""


@pytest.mark.parametrize("seed", ["0", "4242"])
def test_the_installed_command_writes_the_same_bytes_in_fresh_processes(
    tmp_path: Path, seed: str
) -> None:
    path = tmp_path / "openapi.json"

    # The command is this package's own console script: no untrusted input.
    finished = subprocess.run(  # noqa: S603
        [str(COMMAND), str(path)],
        env={**os.environ, "PYTHONHASHSEED": seed, "PYTHONWARNINGS": "error"},
        capture_output=True,
        text=True,
        check=False,
    )

    assert (finished.returncode, finished.stderr) == (0, "")
    assert finished.stdout.startswith(f"Wrote {path}: ")
    assert path.read_text(encoding="utf-8") == render_document(openapi_document())


# The committed contract (I004) ------------------------------------------------------

COMMITTED = Path(__file__).resolve().parents[3] / "contracts" / "openapi.json"
"""The contract in the repository, which the TypeScript client is generated from."""


def test_the_committed_contract_is_what_the_sources_export_now() -> None:
    expected = render_document(openapi_document())

    assert COMMITTED.is_file(), "contracts/openapi.json is missing: run make gen-types"
    assert COMMITTED.read_text(encoding="utf-8") == expected, (
        "contracts/openapi.json is out of date: run make gen-types and commit the "
        "contract with the regenerated client"
    )
