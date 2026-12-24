"""The match view and the snapshot on the wire (spec BG-19, M005, Q010).

The frames are written by hand (``protocol_frames``): they are what a client receives,
and each must read into the models and write back to the same JSON.
"""

import json

import pytest
from protocol_frames import (
    AWAITING_WHITES_OPENING,
    NEW_MONEY_SESSION,
    SNAPSHOT,
    START,
    changed,
    without,
)
from pydantic import ValidationError

from backgammon_protocol.snapshot import MatchSnapshot, MatchView


@pytest.mark.parametrize(
    "view",
    [AWAITING_WHITES_OPENING, NEW_MONEY_SESSION],
    ids=["awaiting-whites-opening", "new-money-session"],
)
def test_a_match_view_reads_and_writes_the_same_json(view: dict[str, object]) -> None:
    parsed = MatchView.model_validate_json(json.dumps(view))

    assert json.loads(parsed.model_dump_json()) == view


def test_a_snapshot_reads_and_writes_the_same_json() -> None:
    parsed = MatchSnapshot.model_validate_json(json.dumps(SNAPSHOT))

    assert json.loads(parsed.model_dump_json()) == SNAPSHOT
    assert parsed.state.game is not None
    assert parsed.state.game.dice == (6, 1)
    assert parsed.state.game.board.white == START


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("settings.length", 0),
        ("settings.max_cube", 0),
        ("settings.variant", ""),
        ("phase", "opening"),
        ("score.white", -1),
        ("game_number", -1),
        ("crawford", "pre_crawford"),
        ("game.turn", "red"),
        ("game.cube.value", 0),
        ("game.cube.owner", "nobody"),
        ("game.dice", [0, 1]),
        ("game.dice", [6, 7]),
        ("game.dice", [6]),
        ("game.dice", [6, 1, 1]),
        ("game.board.white", list(START[:-1])),
        ("game.board.black.6", -1),
        ("game.position_id", "4HPwATDgc/ABMB"),
        ("game.position_id", "4HPwATDgc/ABM"),
        ("resignation", "half"),
        ("winner", "both"),
    ],
)
def test_a_match_view_refuses_values_out_of_range(path: str, value: object) -> None:
    with pytest.raises(ValidationError):
        MatchView.model_validate_json(
            json.dumps(changed(AWAITING_WHITES_OPENING, path, value))
        )


@pytest.mark.parametrize("key", ["game", "resignation", "winner"])
def test_a_match_view_always_has_every_key_null_or_not(key: str) -> None:
    with pytest.raises(ValidationError, match="Field required"):
        MatchView.model_validate_json(json.dumps(without(NEW_MONEY_SESSION, key)))


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("seq", 0),
        ("match_id", ""),
        ("match_id", "m 1"),
        ("seats.white.display_name", ""),
        ("seats.white.display_name", "A" * 65),
        ("seats.black.kind", "robot"),
    ],
)
def test_a_snapshot_refuses_values_out_of_range(path: str, value: object) -> None:
    with pytest.raises(ValidationError):
        MatchSnapshot.model_validate_json(json.dumps(changed(SNAPSHOT, path, value)))
