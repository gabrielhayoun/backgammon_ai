"""The wire contract as one OpenAPI document, ``contracts/openapi.json`` (ADR-006).

The document is the REST document of the app uvicorn serves, with every schema of the
wire protocol added to its components: the WebSocket unions (``ClientMessage``,
``ServerMessage``, ``MatchEvent``) and every model and named type they use, so one file
describes the whole contract. The TypeScript client and its Zod schemas are generated
from it (``make gen-types``), and CI fails when either drifts from what is committed.

The text is canonical: keys sorted at every level, two-space indents, one final
newline. Nothing in it depends on the clock, a random value, a path or the
environment, so every export of the same sources writes the same bytes.

:func:`main` is the ``export-contracts`` command, which ``make gen-types`` runs from
the repository root: ``uv run export-contracts contracts/openapi.json``. It builds the
app the way uvicorn does, reads its document and never serves it.

>>> document = contract_document(
...     {"openapi": "3.1.0", "paths": {}},
...     {"Side": {"enum": ["white", "black"], "type": "string"}},
... )
>>> print(render_document(document), end="")
{
  "components": {
    "schemas": {
      "Side": {
        "enum": [
          "white",
          "black"
        ],
        "type": "string"
      }
    }
  },
  "openapi": "3.1.0",
  "paths": {}
}
"""

import argparse
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from pydantic import JsonValue

from backgammon_protocol import json_schemas
from backgammon_server.main import Ratings, build_application, create_app

__all__ = [
    "DEFAULT_CONTRACT_PATH",
    "SCHEMA_REF_TEMPLATE",
    "ContractError",
    "contract_document",
    "main",
    "openapi_document",
    "render_document",
]

SCHEMA_REF_TEMPLATE: Final = "#/components/schemas/{model}"
"""How the document's references name a schema: OpenAPI's place for them."""

DEFAULT_CONTRACT_PATH: Final = Path("contracts/openapi.json")
"""Where ``export-contracts`` writes, relative to the repository root it runs from."""


class ContractError(ValueError):
    """The REST document and the protocol cannot make one contract."""


def contract_document(
    rest: Mapping[str, JsonValue], schemas: Mapping[str, JsonValue]
) -> dict[str, JsonValue]:
    """Return the REST document with every protocol schema in its components.

    A schema both define must be the same: the REST document's schemas come from the
    same protocol models (BG-23), so a difference means two definitions of one name.

    :param rest: The REST API's OpenAPI document, left unchanged.
    :param schemas: The protocol's schemas by name, with references into
        ``#/components/schemas/``; left unchanged.
    :return: A new document: ``rest`` with ``schemas`` added to
        ``components.schemas``.
    :raises ContractError: If a schema is defined differently on each side, or if
        ``components`` or ``components.schemas`` is not an object.
    """
    document = _copy(rest)
    components = _object_at(document, "components", "components")
    known = _object_at(components, "schemas", "components.schemas")
    for name, schema in schemas.items():
        if name in known and known[name] != schema:
            msg = (
                "the REST document and the protocol define the schema "
                f"{name} differently"
            )
            raise ContractError(msg)
        known[name] = _copy_value(schema)
    return document


def openapi_document() -> dict[str, JsonValue]:
    """Return the whole wire contract as one OpenAPI document.

    The app is built over a development environment of its own, so the process's ``BG_``
    variables play no part (production would refuse to build without a database), and
    it is never served: building it starts no server and no process. It reads no ratings
    report, which the document does not depend on.

    :return: The served app's document with every schema of
        :func:`backgammon_protocol.json_schemas` in its components.
    :raises ContractError: If the app's document and the protocol disagree on a schema.
    """
    return contract_document(
        create_app(
            environ={"BG_ENV": "development"},
            application=build_application(ratings=Ratings()),
        ).openapi(),
        json_schemas(ref_template=SCHEMA_REF_TEMPLATE),
    )


def render_document(document: Mapping[str, JsonValue]) -> str:
    """Return a document as canonical JSON text.

    :param document: Any JSON object.
    :return: The text, with its keys sorted at every level, indented by two spaces,
        non-ASCII characters kept as they are, and one final newline.
    """
    return json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    """Write the wire contract: the ``export-contracts`` command.

    ``export-contracts [PATH]`` writes the document to ``PATH``, by default
    ``contracts/openapi.json`` under the working directory, then prints one line naming
    the file. A path whose folder does not exist is refused, so that a run from
    another directory writes nothing.

    :param argv: The command's arguments; the process's own unless given.
    :return: 0, the exit status of a successful export.
    """
    parser = argparse.ArgumentParser(
        prog="export-contracts",
        description=(
            "Write the wire contract: the REST API's OpenAPI document with every "
            "schema of the wire protocol, from which the TypeScript client is "
            "generated (make gen-types)."
        ),
    )
    parser.add_argument(
        "path",
        nargs="?",
        type=Path,
        default=DEFAULT_CONTRACT_PATH,
        help="the file to write (default: %(default)s, from the repository root)",
    )
    path: Path = parser.parse_args(argv).path
    if not path.parent.is_dir():
        parser.error(
            f"there is no folder {path.parent}: run export-contracts from the "
            "repository root, or name the file to write"
        )
    document = openapi_document()
    path.write_text(render_document(document), encoding="utf-8", newline="\n")
    components = document.get("components")
    schemas = components.get("schemas") if isinstance(components, dict) else None
    print(
        f"Wrote {path}: {_size(document.get('paths'))} paths, {_size(schemas)} schemas."
    )
    return 0


def _size(value: JsonValue | None) -> int:
    """Return how many entries a JSON object has; 0 for anything else."""
    return len(value) if isinstance(value, dict) else 0


def _copy(document: Mapping[str, JsonValue]) -> dict[str, JsonValue]:
    """Return a deep copy of a JSON object."""
    copied: dict[str, JsonValue] = json.loads(json.dumps(document))
    return copied


def _copy_value(value: JsonValue) -> JsonValue:
    """Return a deep copy of any JSON value."""
    copied: JsonValue = json.loads(json.dumps(value))
    return copied


def _object_at(
    parent: dict[str, JsonValue], key: str, field: str
) -> dict[str, JsonValue]:
    """Return the object ``parent[key]``, created empty when it is absent.

    :raises ContractError: If ``parent[key]`` is not an object.
    """
    child = parent.setdefault(key, {})
    if not isinstance(child, dict):
        msg = f"{field} is not an object in the REST document"
        raise ContractError(msg)
    return child
