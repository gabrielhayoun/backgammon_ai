"""A match as the application holds it: seats, players, its row, log and snapshots."""

import pytest
from server_builders import ALICE, BLACK, NOW, RANDOM, WHITE, created

from backgammon_engine import MatchCreated, SeatId, Side
from backgammon_server.application.identity import UserKind
from backgammon_server.application.ids import CmdId, MatchId, TurnId, UserId
from backgammon_server.application.matches import (
    MatchRecord,
    MatchSnapshot,
    Player,
    RecordedEvent,
    Seats,
)

ALICE_ID = UserId("alice")
BOT_ID = UserId("bot-random")


@pytest.mark.parametrize("side", list(Side))
def test_each_side_has_its_seat_holder(side: Side) -> None:
    seats = Seats(white=ALICE_ID, black=BOT_ID)

    assert seats.holder(side) == (ALICE_ID if side is WHITE else BOT_ID)


@pytest.mark.parametrize(
    ("seats", "user_id", "sides"),
    [
        (Seats(white=ALICE_ID, black=BOT_ID), ALICE_ID, {WHITE}),
        (Seats(white=ALICE_ID, black=BOT_ID), BOT_ID, {BLACK}),
        (Seats(white=ALICE_ID, black=ALICE_ID), ALICE_ID, {WHITE, BLACK}),
        (Seats(white=ALICE_ID, black=BOT_ID), UserId("eve"), set()),
    ],
    ids=["white", "black", "hot-seat", "stranger"],
)
def test_a_user_holds_the_sides_whose_seat_is_theirs(
    seats: Seats, user_id: UserId, sides: set[Side]
) -> None:
    assert seats.sides_of(user_id) == sides


def test_a_player_is_a_users_id_name_and_kind() -> None:
    assert Player.of(RANDOM) == Player(
        user_id=BOT_ID, display_name="Bot-Random", kind=UserKind.BOT
    )


def test_a_match_record_holds_at_least_its_creation() -> None:
    with pytest.raises(ValueError, match="at least version 1"):
        MatchRecord(
            match_id=MatchId("m-1"),
            seats=Seats(white=ALICE_ID, black=BOT_ID),
            state=created(),
            version=0,
            created_at=NOW,
            updated_at=NOW,
        )


def test_a_recorded_event_counts_from_one() -> None:
    created_event = MatchCreated(
        settings=created().settings, white=SeatId("alice"), black=SeatId("bob")
    )

    with pytest.raises(ValueError, match="from 1"):
        RecordedEvent(seq=0, event=created_event, cmd_id=None, recorded_at=NOW)
    assert RecordedEvent(
        seq=1, event=created_event, cmd_id=CmdId("c-1"), recorded_at=NOW
    ).cmd_id == CmdId("c-1")


def test_a_snapshots_turn_id_is_its_version() -> None:
    snapshot = MatchSnapshot(
        match_id=MatchId("m-1"),
        white=Player.of(ALICE),
        black=Player.of(RANDOM),
        state=created(),
        version=7,
    )

    assert snapshot.turn_id == TurnId(7)
