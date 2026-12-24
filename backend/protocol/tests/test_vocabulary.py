"""The wire's vocabulary: named closed sets, ids and counts (spec BG-19, M001, M002).

The closed sets carry the engine's values, but they are the protocol's own: these
tests fail when the two vocabularies drift apart, so a renamed engine value never
changes the wire silently (Q011).
"""

import json
import uuid
from enum import Enum
from typing import Final, TypeAliasType, get_args

import pytest
from pydantic import TypeAdapter, ValidationError

from backgammon_engine import DIE_FACES, SLOTS
from backgammon_engine import CrawfordStatus as EngineCrawfordStatus
from backgammon_engine import Phase as EnginePhase
from backgammon_engine import Side as EngineSide
from backgammon_engine import WinLevel as EngineWinLevel
from backgammon_protocol.vocabulary import (
    COMMAND_ID_PATTERN,
    COMMAND_TYPES,
    SLOT_COUNT,
    CommandId,
    CommandType,
    CrawfordStatus,
    DieFace,
    Identifier,
    NodeId,
    Phase,
    PlayId,
    PositionId,
    Side,
    SlotCounts,
    TurnId,
    WinLevel,
)

V7: Final = "01940b2e-6a00-7123-8456-0123456789ab"
"""A UUIDv7, written canonically: version digit 7, variant digit 8."""

COMMAND_IDS: Final = TypeAdapter[uuid.UUID](CommandId)


def values_of(alias: TypeAliasType) -> tuple[object, ...]:
    """Return the values of a named ``Literal`` alias."""
    return get_args(alias.__value__)


@pytest.mark.parametrize(
    ("alias", "engine_enum"),
    [
        (Side, EngineSide),
        (Phase, EnginePhase),
        (WinLevel, EngineWinLevel),
        (CrawfordStatus, EngineCrawfordStatus),
    ],
    ids=["Side", "Phase", "WinLevel", "CrawfordStatus"],
)
def test_each_closed_set_carries_the_engines_values_in_its_order(
    alias: TypeAliasType, engine_enum: type[Enum]
) -> None:
    assert values_of(alias) == tuple(member.value for member in engine_enum)


def test_the_die_faces_are_the_engines() -> None:
    assert values_of(DieFace) == DIE_FACES


def test_the_command_types_are_listed_in_their_canonical_order() -> None:
    assert values_of(CommandType) == COMMAND_TYPES
    assert COMMAND_TYPES == (
        "roll",
        "submit_play",
        "offer_double",
        "respond_double",
        "offer_resign",
        "respond_resign",
        "ready",
    )


# --------------------------------------------------------------------- command ids


def test_a_uuid7_reads_and_writes_in_its_canonical_form() -> None:
    parsed = COMMAND_IDS.validate_json(json.dumps(V7))

    assert parsed == uuid.UUID(V7)
    assert parsed.version == 7
    assert COMMAND_IDS.dump_json(parsed).decode() == json.dumps(V7)


@pytest.mark.parametrize(
    "text",
    [
        pytest.param(V7.upper(), id="upper-case"),
        pytest.param(V7.replace("-", ""), id="no-hyphens"),
        pytest.param("{" + V7 + "}", id="braces"),
        pytest.param("urn:uuid:" + V7, id="urn"),
        pytest.param(V7[:-1], id="35-characters"),
        pytest.param("", id="empty"),
        pytest.param("01940b2e-6a00-4123-8456-0123456789ab", id="version-4"),
        pytest.param("01940b2e-6a00-7123-0456-0123456789ab", id="ncs-variant"),
        pytest.param("01940b2e-6a00-7123-c456-0123456789ab", id="microsoft-variant"),
        pytest.param("00000000-0000-0000-0000-000000000000", id="nil"),
        pytest.param("ffffffff-ffff-ffff-ffff-ffffffffffff", id="max"),
        pytest.param("01940b2e-6a00-7123-8456-0123456789ag", id="not-hex"),
    ],
)
def test_a_command_id_in_any_other_form_is_refused(text: str) -> None:
    with pytest.raises(ValidationError, match="UUIDv7"):
        COMMAND_IDS.validate_json(json.dumps(text))


def test_a_command_id_is_text_on_the_wire() -> None:
    with pytest.raises(ValidationError, match="UUID input should be a string"):
        COMMAND_IDS.validate_json("17")


def test_a_uuid_of_another_version_is_refused_in_python_too() -> None:
    with pytest.raises(ValidationError, match="UUIDv7"):
        COMMAND_IDS.validate_python(uuid.UUID("01940b2e-6a00-4123-8456-0123456789ab"))

    assert COMMAND_IDS.validate_python(uuid.UUID(V7)) == uuid.UUID(V7)


def test_the_canonical_pattern_is_the_command_ids_schema() -> None:
    schema = COMMAND_IDS.json_schema()

    assert schema["type"] == "string"
    assert schema["format"] == "uuid"
    assert schema["pattern"] == COMMAND_ID_PATTERN


# --------------------------------------------------------------------- ids and counts


@pytest.mark.parametrize(
    "ids",
    [TypeAdapter[int](TurnId), TypeAdapter[int](PlayId), TypeAdapter[int](NodeId)],
    ids=["turn", "play", "node"],
)
def test_turn_play_and_node_ids_count_from_zero(ids: TypeAdapter[int]) -> None:
    assert ids.validate_json("0") == 0
    with pytest.raises(ValidationError, match="greater than or equal to 0"):
        ids.validate_json("-1")


POSITION_IDS: Final = TypeAdapter[str](PositionId)


@pytest.mark.parametrize(
    "text",
    ["4HPwATDgc/ABMA", "sGfwATDgc/ABMA", "AAAAAAAAAAAAAA", "/////////////w"],
    ids=["start", "after-3-1", "all-off", "full-key"],
)
def test_a_position_id_is_14_base64_characters(text: str) -> None:
    assert POSITION_IDS.validate_json(json.dumps(text)) == text


@pytest.mark.parametrize(
    "text",
    ["4HPwATDgc/ABM", "4HPwATDgc/ABMAA", "4HPwATDgc/ABMB", "4HPwATDgc-ABMA", ""],
    ids=["13", "15", "padding-bits", "url-safe", "empty"],
)
def test_a_position_id_refuses_any_other_text(text: str) -> None:
    with pytest.raises(ValidationError, match="String should match pattern"):
        POSITION_IDS.validate_json(json.dumps(text))


IDENTIFIERS: Final = TypeAdapter[str](Identifier)


@pytest.mark.parametrize("text", ["m", "match-1_X", "a" * 64, V7])
def test_an_identifier_is_url_safe_text_of_at_most_64_characters(text: str) -> None:
    assert IDENTIFIERS.validate_json(json.dumps(text)) == text


@pytest.mark.parametrize(
    "text",
    ["", "a" * 65, "a b", "a/b", "é"],
    ids=["empty", "65", "space", "slash", "accent"],
)
def test_an_identifier_refuses_anything_else(text: str) -> None:
    with pytest.raises(ValidationError, match="String should"):
        IDENTIFIERS.validate_json(json.dumps(text))


COUNTS: Final = TypeAdapter[tuple[int, ...]](SlotCounts)


def test_a_side_has_as_many_slots_as_the_engines_board() -> None:
    assert SLOT_COUNT == SLOTS


def test_slot_counts_are_26_counts_from_zero() -> None:
    counts = [0] * 26

    assert COUNTS.validate_json(json.dumps(counts)) == tuple(counts)


@pytest.mark.parametrize(
    "counts",
    [[0] * 25, [0] * 27, [-1] + [0] * 25],
    ids=["25-slots", "27-slots", "negative"],
)
def test_slot_counts_refuse_another_length_or_a_negative_count(
    counts: list[int],
) -> None:
    with pytest.raises(ValidationError):
        COUNTS.validate_json(json.dumps(counts))


def test_named_types_are_named_definitions_of_the_schema() -> None:
    schema = TypeAdapter[object](tuple[Side, DieFace, CommandId, TurnId]).json_schema()

    assert {"Side", "DieFace", "CommandId", "TurnId"} <= set(schema["$defs"])
