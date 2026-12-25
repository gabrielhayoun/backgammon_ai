"""The JSON Schema of the wire contract: every union and REST body (spec BG-19, Q014).

:func:`json_schemas` returns every schema definition by name: the unions
(``ClientMessage``, ``ServerMessage``, ``WatcherMessage``, ``MatchEvent``,
``CommandMessage`` and the Bot API's ``BotClientMessage`` and ``BotServerMessage``,
each a ``oneOf`` with a ``discriminator`` on ``type``), the REST bodies, and every
model and named type they use. References are built from a template, so BG-25 can pass
``"#/components/schemas/{model}"`` and merge the result into
``contracts/openapi.json``, from which the TypeScript client is generated (ADR-006).

:func:`export_json_schema` writes them as one JSON Schema document, with sorted keys:
the same text in every run, every process and every hash seed.

>>> schemas = json_schemas()
>>> schemas["ClientMessage"]["discriminator"]["propertyName"]
'type'
>>> schemas["Side"]
{'enum': ['white', 'black'], 'type': 'string'}
"""

import json
from typing import Final

from pydantic import JsonValue, TypeAdapter

from backgammon_protocol.arena import (
    Exhibitions,
    ExhibitionSummary,
    StartExhibitionRequest,
    WatcherMessage,
)
from backgammon_protocol.bot import (
    BotClientMessage,
    BotDecisions,
    BotMatchRequest,
    BotServerMessage,
)
from backgammon_protocol.bot_matches import BotMatchDetail, BotMatches
from backgammon_protocol.catalogue import BotCatalogue
from backgammon_protocol.events import MatchEvent
from backgammon_protocol.history import MatchHistory, MatchReplay
from backgammon_protocol.messages import (
    PROTOCOL_VERSION,
    ClientMessage,
    CommandMessage,
    ServerMessage,
)
from backgammon_protocol.rest import CreateMatchRequest, ErrorResponse, HealthResponse
from backgammon_protocol.snapshot import MatchSnapshot, UserView

__all__ = [
    "DEFAULT_REF_TEMPLATE",
    "JSON_SCHEMA_DIALECT",
    "export_json_schema",
    "json_schemas",
]

DEFAULT_REF_TEMPLATE: Final = "#/$defs/{model}"
"""References into the definitions of one JSON Schema document."""

JSON_SCHEMA_DIALECT: Final = "https://json-schema.org/draft/2020-12/schema"
"""The JSON Schema draft Pydantic writes, and OpenAPI 3.1 uses."""

_ROOTS: Final[tuple[tuple[str, TypeAdapter[object]], ...]] = (
    ("ClientMessage", TypeAdapter[object](ClientMessage)),
    ("ServerMessage", TypeAdapter[object](ServerMessage)),
    ("WatcherMessage", TypeAdapter[object](WatcherMessage)),
    ("MatchEvent", TypeAdapter[object](MatchEvent)),
    ("CommandMessage", TypeAdapter[object](CommandMessage)),
    ("BotClientMessage", TypeAdapter[object](BotClientMessage)),
    ("BotServerMessage", TypeAdapter[object](BotServerMessage)),
    ("BotDecisions", TypeAdapter[object](BotDecisions)),
    ("BotMatchRequest", TypeAdapter[object](BotMatchRequest)),
    ("BotMatches", TypeAdapter[object](BotMatches)),
    ("BotMatchDetail", TypeAdapter[object](BotMatchDetail)),
    ("BotCatalogue", TypeAdapter[object](BotCatalogue)),
    ("CreateMatchRequest", TypeAdapter[object](CreateMatchRequest)),
    ("StartExhibitionRequest", TypeAdapter[object](StartExhibitionRequest)),
    ("ExhibitionSummary", TypeAdapter[object](ExhibitionSummary)),
    ("Exhibitions", TypeAdapter[object](Exhibitions)),
    ("MatchSnapshot", TypeAdapter[object](MatchSnapshot)),
    ("UserView", TypeAdapter[object](UserView)),
    ("MatchHistory", TypeAdapter[object](MatchHistory)),
    ("MatchReplay", TypeAdapter[object](MatchReplay)),
    ("HealthResponse", TypeAdapter[object](HealthResponse)),
    ("ErrorResponse", TypeAdapter[object](ErrorResponse)),
)
"""The schemas the contract exports by name; everything they use comes along."""


def json_schemas(*, ref_template: str = DEFAULT_REF_TEMPLATE) -> dict[str, JsonValue]:
    """Return every schema of the wire contract, by name.

    The schemas are those of validation: what the models accept, which for these
    models is also exactly what they write.

    :param ref_template: How a reference names a definition; ``{model}`` stands for
        its name.
    :return: The unions, the REST bodies, and every model and named type they use.
    """
    keyed, definitions = TypeAdapter.json_schemas(
        [(name, "validation", adapter) for name, adapter in _ROOTS],
        ref_template=ref_template,
    )
    schemas: dict[str, JsonValue] = dict(definitions.get("$defs", {}))
    for (name, _mode), schema in keyed.items():
        schemas.setdefault(name, schema)
    return schemas


def export_json_schema() -> str:
    """Return the whole contract as one JSON Schema document, in canonical text.

    :return: The document, with its keys sorted, indented by two spaces, and ending
        with one newline.
    """
    document = {
        "$schema": JSON_SCHEMA_DIALECT,
        "title": f"Backgammon wire protocol, version {PROTOCOL_VERSION}",
        "$defs": json_schemas(),
    }
    return json.dumps(document, indent=2, sort_keys=True) + "\n"
