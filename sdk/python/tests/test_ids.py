"""Command ids: UUIDv7s that the protocol accepts (BG-51, F002, Q013)."""

import time
from uuid import UUID

from hypothesis import given
from hypothesis import strategies as st

from backgammon_bot.ids import uuid7
from backgammon_protocol import RollMessage

MAX_MS = (1 << 48) - 1


def test_a_new_id_is_a_version_7_uuid_with_the_rfc_variant() -> None:
    made = uuid7()

    assert made.version == 7
    assert made.variant == "specified in RFC 4122"


def test_the_first_48_bits_are_the_unix_time_in_milliseconds() -> None:
    before = time.time_ns() // 1_000_000
    made = uuid7()
    after = time.time_ns() // 1_000_000

    assert before <= made.int >> 80 <= after


def test_ids_made_at_the_same_instant_differ() -> None:
    assert uuid7(now_ms=1_700_000_000_000) != uuid7(now_ms=1_700_000_000_000)


def test_the_clock_and_the_entropy_can_be_given() -> None:
    made = uuid7(now_ms=0x018C_0000_0001, entropy=bytes(range(1, 11)))

    assert str(made) == "018c0000-0001-7102-8304-05060708090a"


@given(
    now_ms=st.integers(min_value=0, max_value=MAX_MS),
    entropy=st.binary(min_size=10, max_size=10),
)
def test_every_id_is_a_command_id_the_protocol_accepts(
    now_ms: int, entropy: bytes
) -> None:
    made = uuid7(now_ms=now_ms, entropy=entropy)

    roll = RollMessage.model_validate_json(
        f'{{"type": "roll", "cmd_id": "{made}", "turn_id": 1}}'
    )
    assert roll.cmd_id == made
    assert isinstance(made, UUID)
    assert made.int >> 80 == now_ms
