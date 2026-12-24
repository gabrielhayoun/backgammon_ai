"""The base of every wire model: strict, frozen, closed values (spec BG-19, Q002)."""

import pytest
from pydantic import Field, ValidationError

from backgammon_protocol.base import WireModel


class Sample(WireModel):
    """A model built on the base, for these tests only."""

    count: int = Field(ge=0)
    """How many there are."""

    from_point: int = Field(alias="from")
    """A field whose wire name is a Python keyword."""

    label: str | None = None
    """An optional label."""


SAMPLE = Sample.model_validate({"count": 2, "from": 13})


def test_a_model_cannot_be_changed_in_place() -> None:
    field = "count"

    with pytest.raises(ValidationError, match="frozen"):
        setattr(SAMPLE, field, 3)


def test_equal_models_are_equal_values_with_equal_hashes() -> None:
    twin = Sample.model_validate_json('{"count": 2, "from": 13}')

    assert twin == SAMPLE
    assert hash(twin) == hash(SAMPLE)


def test_an_unknown_field_is_refused() -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Sample.model_validate_json('{"count": 2, "from": 13, "colour": "red"}')


@pytest.mark.parametrize(
    "count", ['"2"', "2.0", "true"], ids=["text", "float", "boolean"]
)
def test_values_are_never_coerced(count: str) -> None:
    with pytest.raises(ValidationError, match="valid integer"):
        Sample.model_validate_json(f'{{"count": {count}, "from": 13}}')


def test_a_model_serialises_with_its_wire_names() -> None:
    assert SAMPLE.model_dump_json() == '{"count":2,"from":13,"label":null}'


def test_the_python_name_of_an_aliased_field_is_not_a_wire_name() -> None:
    with pytest.raises(ValidationError, match="from"):
        Sample.model_validate_json('{"count": 2, "from_point": 13}')


def test_attribute_docstrings_describe_the_fields_in_the_schema() -> None:
    properties = Sample.model_json_schema()["properties"]

    assert properties["count"]["description"] == "How many there are."
    assert properties["from"]["description"] == (
        "A field whose wire name is a Python keyword."
    )
