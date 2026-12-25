"""The JSON Schema export: every union and body, byte-stable (spec BG-19, U019, I005).

BG-25 merges ``json_schemas(ref_template="#/components/schemas/{model}")`` into
``contracts/openapi.json``; these tests pin what it can rely on.
"""

import json
import os
import subprocess
import sys
from collections.abc import Iterator
from typing import Final

import pytest

from backgammon_protocol.messages import PROTOCOL_VERSION
from backgammon_protocol.schema import (
    JSON_SCHEMA_DIALECT,
    export_json_schema,
    json_schemas,
)

OPENAPI_REFS: Final = "#/components/schemas/{model}"

ROOTS: Final = (
    "ClientMessage",
    "ServerMessage",
    "WatcherMessage",
    "MatchEvent",
    "CommandMessage",
    "BotClientMessage",
    "BotServerMessage",
    "BotDecisions",
    "BotMatchRequest",
    "CreateMatchRequest",
    "StartExhibitionRequest",
    "ExhibitionSummary",
    "Exhibitions",
    "MatchSnapshot",
    "UserView",
    "MatchHistory",
    "MatchReplay",
    "HealthResponse",
    "ErrorResponse",
)


def references(value: object) -> Iterator[str]:
    """Yield every reference of a schema: ``$ref`` values and discriminator mappings."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "$ref" and isinstance(item, str):
                yield item
            elif key == "mapping" and isinstance(item, dict):
                yield from (
                    target for target in item.values() if isinstance(target, str)
                )
            else:
                yield from references(item)
    elif isinstance(value, list):
        for item in value:
            yield from references(item)


def test_the_export_holds_every_union_every_body_and_the_named_types() -> None:
    schemas = json_schemas()

    assert set(ROOTS) <= set(schemas)
    assert {"Side", "CommandId", "TurnId", "MatchFormat", "PlayGraphView"} <= set(
        schemas
    )


@pytest.mark.parametrize(
    ("union", "members"),
    [
        ("ClientMessage", 8),
        ("ServerMessage", 6),
        ("WatcherMessage", 5),
        ("MatchEvent", 15),
        ("CommandMessage", 7),
        ("BotClientMessage", 2),
        ("BotServerMessage", 3),
    ],
)
def test_each_message_union_is_one_of_its_members_discriminated_on_type(
    union: str, members: int
) -> None:
    schema = json_schemas()[union]
    assert isinstance(schema, dict)
    one_of = schema["oneOf"]
    discriminator = schema["discriminator"]
    assert isinstance(one_of, list)
    assert isinstance(discriminator, dict)

    assert len(one_of) == members
    assert discriminator["propertyName"] == "type"
    mapping = discriminator["mapping"]
    assert isinstance(mapping, dict)
    assert len(mapping) == members


def test_references_follow_the_template_and_name_existing_definitions() -> None:
    schemas = json_schemas(ref_template=OPENAPI_REFS)
    prefix = OPENAPI_REFS.removesuffix("{model}")

    found = list(references(schemas))

    assert found
    assert all(reference.startswith(prefix) for reference in found)
    assert {reference.removeprefix(prefix) for reference in found} <= set(schemas)


def test_every_key_of_every_model_is_required_null_or_not() -> None:
    for name, schema in json_schemas().items():
        if isinstance(schema, dict) and "properties" in schema:
            properties = schema["properties"]
            required = schema.get("required", [])
            assert isinstance(properties, dict)
            assert isinstance(required, list)
            assert set(required) == set(properties), name


def test_the_document_is_a_json_schema_of_the_current_version() -> None:
    text = export_json_schema()
    document = json.loads(text)

    assert document["$schema"] == JSON_SCHEMA_DIALECT
    assert str(PROTOCOL_VERSION) in document["title"]
    assert document["$defs"] == json_schemas()


def test_the_document_is_canonical_text_with_one_final_newline() -> None:
    text = export_json_schema()

    assert text == json.dumps(json.loads(text), indent=2, sort_keys=True) + "\n"
    assert not text.endswith("\n\n")


def test_the_export_is_the_same_text_every_time() -> None:
    assert export_json_schema() == export_json_schema()


EXPORT_SCRIPT: Final = (
    "import sys\n"
    "from backgammon_protocol.schema import export_json_schema\n"
    "sys.stdout.write(export_json_schema())\n"
)


@pytest.mark.parametrize("seed", ["0", "4242"])
def test_the_export_is_the_same_text_in_another_process_and_hash_seed(
    seed: str,
) -> None:
    # The command is this interpreter and a constant script: no untrusted input.
    exported = subprocess.run(  # noqa: S603
        [sys.executable, "-c", EXPORT_SCRIPT],
        env={**os.environ, "PYTHONHASHSEED": seed},
        capture_output=True,
        text=True,
        check=True,
    )

    assert exported.stdout == export_json_schema()
