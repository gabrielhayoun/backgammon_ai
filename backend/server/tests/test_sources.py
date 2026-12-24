"""The production and seeded sources: dice, the clock and new ids."""

import re
import string
import time
import uuid
from datetime import timedelta
from typing import Final

import pytest

from backgammon_engine import DIE_FACES, Dice
from backgammon_server.application.ports import Clock, DiceSource, IdSource
from backgammon_server.infrastructure.clock import SystemClock
from backgammon_server.infrastructure.dice import SecureDiceSource, SeededDiceSource
from backgammon_server.infrastructure.ids import RandomIdSource

ROLLS = 600
"""Enough rolls for every face to show on both dice: the chance that some face is
missing from one die after 600 rolls is about 3e-47."""


def faces_shown(source: DiceSource) -> tuple[set[int], set[int]]:
    rolls = [source.roll() for _ in range(ROLLS)]
    return {dice.first for dice in rolls}, {dice.second for dice in rolls}


@pytest.mark.parametrize(
    "source", [SecureDiceSource(), SeededDiceSource(7)], ids=["secure", "seeded"]
)
def test_both_dice_show_every_face_and_only_faces(source: DiceSource) -> None:
    first, second = faces_shown(source)

    assert first == second == set(DIE_FACES)


def test_seeded_dice_repeat_for_the_same_seed_and_differ_across_seeds() -> None:
    def rolls(seed: int) -> list[Dice]:
        source = SeededDiceSource(seed)
        return [source.roll() for _ in range(30)]

    assert rolls(11) == rolls(11)
    assert rolls(11) != rolls(12)


def test_seeded_dice_keep_their_sequence_across_python_versions() -> None:
    source = SeededDiceSource(2026)

    # The faces of random.Random(2026).random(), one die per draw: Python keeps the
    # sequence of random() stable for a given integer seed.
    assert [source.roll() for _ in range(5)] == [
        Dice(1, 4),
        Dice(4, 6),
        Dice(1, 2),
        Dice(4, 4),
        Dice(5, 4),
    ]


def test_the_system_clock_tells_the_time_in_utc() -> None:
    clock: Clock = SystemClock()

    first, second = clock.now(), clock.now()

    assert first.utcoffset() == timedelta(0)
    assert first <= second


def test_user_and_match_ids_are_distinct_uuid4_strings() -> None:
    ids: IdSource = RandomIdSource()

    made = [ids.new_user_id() for _ in range(50)] + [
        ids.new_match_id() for _ in range(50)
    ]

    assert len(set(made)) == 100
    assert all(uuid.UUID(made_id).version == 4 for made_id in made)
    assert all(str(uuid.UUID(made_id)) == made_id for made_id in made)


def test_bot_token_ids_are_distinct_uuid4_strings_and_no_secret() -> None:
    ids: IdSource = RandomIdSource()

    made = [ids.new_bot_token_id() for _ in range(50)]

    assert len(set(made)) == 50
    assert all(uuid.UUID(made_id).version == 4 for made_id in made)
    assert not any(made_id.startswith("bgb_") for made_id in made)


def test_session_ids_are_long_url_safe_and_distinct() -> None:
    ids: IdSource = RandomIdSource()
    url_safe = set(string.ascii_letters + string.digits + "-_")

    made = [ids.new_session_id() for _ in range(50)]

    assert len(set(made)) == 50
    assert all(len(session_id) >= 43 for session_id in made)
    assert all(set(session_id) <= url_safe for session_id in made)


UUID7: Final = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
"""A UUIDv7 in its canonical form, as the protocol checks a client's command id."""


def test_command_ids_are_distinct_uuid7_strings_in_their_canonical_form() -> None:
    ids: IdSource = RandomIdSource()

    made = [ids.new_cmd_id() for _ in range(100)]

    assert len(set(made)) == 100
    assert all(UUID7.match(cmd_id) for cmd_id in made)
    assert {uuid.UUID(cmd_id).version for cmd_id in made} == {7}
    assert {uuid.UUID(cmd_id).variant for cmd_id in made} == {uuid.RFC_4122}


def test_a_command_id_starts_with_the_millisecond_it_was_made() -> None:
    before = time.time_ns() // 1_000_000

    cmd_id = RandomIdSource().new_cmd_id()

    after = time.time_ns() // 1_000_000
    assert before <= uuid.UUID(cmd_id).int >> 80 <= after
