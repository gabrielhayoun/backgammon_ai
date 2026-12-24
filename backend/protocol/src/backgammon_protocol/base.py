"""The base of every wire model: a strict, frozen value closed to extra fields.

The protocol's models are the contract that both sides check, so a model accepts
exactly what its JSON Schema states (spec BG-19, Q002):

- **strict**: no coercion, so ``"17"`` is not an integer and ``1`` is not a boolean;
- **closed**: a field the model does not declare is refused, never ignored;
- **frozen**: a model is an immutable, hashable value;
- **wire names**: a field whose wire name is a Python keyword, such as ``from``, is
  declared under another name with the wire name as its alias, and models are read and
  written with the wire name only;
- **documented**: each field's docstring becomes its description in the JSON Schema,
  and from there a comment in the generated TypeScript.

Wire data is validated in JSON mode (``model_validate_json`` or the parse functions of
:mod:`backgammon_protocol.messages`), where strict validation still reads JSON arrays
into tuples and text into UUIDs and datetimes; Python-mode validation of a dictionary
decoded from JSON would refuse those.
"""

from pydantic import BaseModel, ConfigDict

__all__ = ["WireModel"]


class WireModel(BaseModel):
    """The base of every model of the protocol: a strict, frozen, closed value.

    Subclasses declare their fields with type hints and document each one with an
    attribute docstring.
    """

    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        serialize_by_alias=True,
        use_attribute_docstrings=True,
    )
