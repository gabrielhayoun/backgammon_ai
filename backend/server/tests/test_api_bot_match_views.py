"""A bot's match reads, as wire values (spec BG-60, U003).

Each mapping is checked against hand-written expectations, never against itself.
"""

from datetime import timedelta

import pytest
from server_builders import (
    ALICE,
    MONEY_JACOBY,
    NOW,
    RANDOM,
    THREE_POINTS,
    created,
    match_over,
    run,
)

import backgammon_protocol as wire
from backgammon_engine import Dice, MatchState, Side, StartGame
from backgammon_server.api.cursors import encode_cursor
from backgammon_server.api.views import (
    bot_match_detail_view,
    bot_match_line_view,
    bot_matches_view,
)
from backgammon_server.application import (
    BotMatchLine,
    BotMatchPage,
    BotMatchReport,
    HistoryCursor,
    HistoryEntry,
    MatchId,
    MatchRecord,
    MatchSummary,
    PendingDecision,
    Player,
    Seats,
    TurnId,
    UserId,
)

ALICE_VIEW = wire.UserView(id="alice", display_name="Alice", kind="guest")
RANDOM_VIEW = wire.UserView(id="bot-random", display_name="Bot-Random", kind="bot")


def a_line(
    side: Side,
    state: MatchState,
    *,
    owes: bool = False,
    updated: timedelta = timedelta(0),
) -> BotMatchLine:
    """Return Alice (White) against the Random bot (Black), from the bot's ``side``."""
    record = MatchRecord(
        match_id=MatchId("m-1"),
        seats=Seats(white=ALICE.id, black=RANDOM.id),
        state=state,
        version=5,
        created_at=NOW,
        updated_at=NOW + updated,
    )
    return BotMatchLine(
        summary=MatchSummary(
            entry=HistoryEntry.of(record),
            white=Player.of(ALICE),
            black=Player.of(RANDOM),
            sides=frozenset({side}),
        ),
        owes_decision=owes,
    )


def test_a_match_in_progress_shows_its_opponent_side_and_what_it_owes() -> None:
    state = run(created(THREE_POINTS), StartGame(opening=Dice(3, 1)))

    view = bot_match_line_view(a_line(Side.WHITE, state, owes=True))

    assert view == wire.BotMatchSummary(
        match_id="m-1",
        side="white",
        opponent=RANDOM_VIEW,
        format=wire.MatchToPoints(type="match", length=3),
        score=wire.ScoreView(white=0, black=0),
        status="in_progress",
        owes_decision=True,
        winner=None,
        result=None,
        started_at=NOW,
        finished_at=None,
    )


def test_a_match_the_bot_won_shows_the_result_from_its_side() -> None:
    state = match_over()
    line = a_line(Side.WHITE, state, updated=timedelta(minutes=30))

    view = bot_match_line_view(line)

    assert view == wire.BotMatchSummary(
        match_id="m-1",
        side="white",
        opponent=RANDOM_VIEW,
        format=wire.MatchToPoints(type="match", length=5),
        score=wire.ScoreView(white=state.score.white, black=state.score.black),
        status="finished",
        owes_decision=False,
        winner="white",
        result="won",
        started_at=NOW,
        finished_at=NOW + timedelta(minutes=30),
    )


def test_a_match_the_bot_lost_shows_the_other_player_as_its_opponent() -> None:
    view = bot_match_line_view(a_line(Side.BLACK, match_over()))

    assert (view.side, view.result, view.winner, view.opponent) == (
        "black",
        "lost",
        "white",
        ALICE_VIEW,
    )


def test_a_money_session_is_shown_with_its_jacoby_rule() -> None:
    view = bot_match_line_view(a_line(Side.WHITE, created(MONEY_JACOBY)))

    assert view.format == wire.MoneySession(type="money", jacoby=True)


def test_a_page_carries_the_opaque_cursor_of_the_next_page() -> None:
    line = a_line(Side.WHITE, created(THREE_POINTS))
    cursor = HistoryCursor(started_at=NOW, match_id=MatchId("m-1"))

    view = bot_matches_view(BotMatchPage(matches=(line,), next_cursor=cursor))
    last = bot_matches_view(BotMatchPage(matches=(), next_cursor=None))

    assert view.matches == (bot_match_line_view(line),)
    assert view.next_cursor == encode_cursor(cursor)
    assert last == wire.BotMatches(matches=(), next_cursor=None)


def test_a_detail_adds_the_view_the_seq_and_the_decision_the_bot_owes() -> None:
    state = run(created(THREE_POINTS), StartGame(opening=Dice(3, 1)))
    decision = PendingDecision(
        match_id=MatchId("m-1"),
        user_id=UserId("alice"),
        side=Side.WHITE,
        turn_id=TurnId(2),
        state=state,
    )
    line = a_line(Side.WHITE, state, owes=True)

    view = bot_match_detail_view(
        BotMatchReport(line=line, state=state, version=2, decision=decision)
    )

    assert view.model_dump(exclude={"seq", "state", "decision"}) == (
        bot_match_line_view(line).model_dump()
    )
    assert view.seq == 2
    assert view.state == wire.match_view(state)
    assert view.decision == wire.bot_decision(
        MatchId("m-1"), state, Side.WHITE, turn_id=2
    )


@pytest.mark.parametrize("version", [1, 40])
def test_a_detail_that_owes_nothing_carries_no_decision(version: int) -> None:
    state = match_over()

    view = bot_match_detail_view(
        BotMatchReport(
            line=a_line(Side.BLACK, state), state=state, version=version, decision=None
        )
    )

    assert view.decision is None
    assert view.seq == version
    assert view.state.phase == "match_over"
