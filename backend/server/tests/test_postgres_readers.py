"""Checked reads of stored values, narrowed from ``object`` (spec BG-35, U003)."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from backgammon_engine import Side
from backgammon_server.infrastructure.postgres.readers import (
    CodecError,
    as_bool,
    as_int,
    as_member,
    as_moment,
    as_object,
    as_optional_text,
    as_sequence,
    as_text,
    field,
)

WHERE = "the snapshot's game"


def test_a_field_is_read_by_its_key() -> None:
    assert field({"dice": [3, 1]}, "dice", WHERE) == [3, 1]


def test_a_missing_field_is_refused_naming_it_and_where_it_was_looked_for() -> None:
    with pytest.raises(CodecError, match=r"the snapshot's game has no 'dice'"):
        field({"turn": "white"}, "dice", WHERE)


@pytest.mark.parametrize(
    ("read", "good", "bad", "expected"),
    [
        (as_object, {"a": 1}, [1], "an object"),
        (as_sequence, [1, 2], {"a": 1}, "a list"),
        (as_sequence, (1, 2), "12", "a list"),
        (as_text, "white", 3, "text"),
        (as_int, 3, True, "a whole number"),
        (as_int, 0, "3", "a whole number"),
        (as_int, -2, 3.0, "a whole number"),
        (as_bool, False, 1, "true or false"),
        (as_bool, True, None, "true or false"),
    ],
    ids=lambda value: getattr(value, "__name__", None),
)
def test_each_reader_returns_its_type_and_refuses_the_others(
    read: object, good: object, bad: object, expected: str
) -> None:
    assert callable(read)

    assert read(good, WHERE) == good
    with pytest.raises(CodecError) as raised:
        read(bad, WHERE)

    message = str(raised.value)
    assert message.startswith(f"{WHERE}: expected {expected}")
    assert type(bad).__name__ in message or "null" in message


def test_a_boolean_is_not_a_number_and_a_number_is_not_a_boolean() -> None:
    for boolean in (True, False):
        with pytest.raises(CodecError):
            as_int(boolean, WHERE)
    for number in (0, 1):
        with pytest.raises(CodecError):
            as_bool(number, WHERE)


def test_optional_text_is_text_or_null() -> None:
    assert as_optional_text(None, WHERE) is None
    assert as_optional_text("c-1", WHERE) == "c-1"
    with pytest.raises(CodecError, match="expected text or null, not int"):
        as_optional_text(7, WHERE)


def test_a_moment_reads_back_in_utc_whatever_its_zone() -> None:
    paris = datetime(2026, 12, 24, 13, 0, tzinfo=timezone(timedelta(hours=1)))

    moment = as_moment(paris, WHERE)

    assert moment == paris
    assert moment.tzinfo is UTC
    assert moment.hour == 12


NAIVE = datetime(2026, 12, 24, 12, 0)  # noqa: DTZ001 (the case under test)


@pytest.mark.parametrize("bad", [NAIVE, "2026-12-24T12:00:00Z"], ids=["naive", "text"])
def test_a_moment_must_be_a_time_with_its_zone(bad: object) -> None:
    with pytest.raises(CodecError, match="expected a time with its time zone"):
        as_moment(bad, WHERE)


def test_an_enum_member_is_read_by_its_value() -> None:
    assert as_member(Side, "black", WHERE) is Side.BLACK


@pytest.mark.parametrize("bad", ["purple", 3])
def test_an_unknown_enum_value_is_refused_listing_the_known_ones(bad: object) -> None:
    with pytest.raises(CodecError) as raised:
        as_member(Side, bad, WHERE)

    message = str(raised.value)
    assert message.startswith(f"{WHERE}: expected one of 'white', 'black'")


def test_a_codec_error_is_a_value_error() -> None:
    assert issubclass(CodecError, ValueError)
