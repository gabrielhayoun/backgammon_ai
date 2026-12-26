"""Application values to wire values, and wire bodies to responses (BG-23, U005)."""

from datetime import date, timedelta
from typing import get_args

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
    turn_start,
)

import backgammon_protocol as wire
from backgammon_engine import (
    Dice,
    MatchSettings,
    MatchState,
    OpeningRolled,
    Side,
    StartGame,
)
from backgammon_server.api.cursors import encode_cursor
from backgammon_server.api.views import (
    JSON_MEDIA_TYPE,
    MATCH_RESULTS,
    USER_KINDS,
    analysis_view,
    catalogue_view,
    commentary_views,
    history_view,
    new_match,
    replay_view,
    snapshot_view,
    summary_view,
    user_view,
    wire_response,
)
from backgammon_server.application import (
    AgainstBot,
    BotRating,
    CatalogueBot,
    CatalogueListing,
    Commentary,
    FoldedEvent,
    HistoryCursor,
    HistoryEntry,
    HistoryPage,
    HotSeat,
    MatchId,
    MatchRecord,
    MatchReplay,
    MatchResult,
    MatchSnapshot,
    MatchSummary,
    NewMatch,
    Player,
    PositionAnalysis,
    Principal,
    PubEvalRecord,
    RatingsRun,
    RecordedEvent,
    Seats,
    SideChances,
    User,
    UserId,
    UserKind,
)

BOT = UserId("bot-random")


def test_every_user_kind_has_its_own_wire_name() -> None:
    assert set(USER_KINDS) == set(UserKind)
    assert sorted(USER_KINDS.values()) == sorted(get_args(wire.UserKind.__value__))


@pytest.mark.parametrize(("user", "kind"), [(ALICE, "guest"), (RANDOM, "bot")])
def test_a_principal_and_a_player_show_as_the_same_user(
    user: User, kind: wire.UserKind
) -> None:
    view = wire.UserView(id=user.id, display_name=user.display_name, kind=kind)

    assert user_view(Principal.of(user)) == view
    assert user_view(Player.of(user)) == view


def test_a_snapshot_shows_its_version_as_seq_and_its_players_as_seats() -> None:
    snapshot = MatchSnapshot(
        match_id=MatchId("match-1"),
        white=Player.of(ALICE),
        black=Player.of(RANDOM),
        state=created(),
        version=1,
    )
    seats = wire.SeatsView(
        white=wire.UserView(id="alice", display_name="Alice", kind="guest"),
        black=wire.UserView(id="bot-random", display_name="Bot-Random", kind="bot"),
    )

    assert snapshot_view(snapshot) == wire.match_snapshot(
        "match-1", 1, seats, created()
    )


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (
            '{"opponent": "random", "format": {"type": "match", "length": 5}, '
            '"difficulty": null}',
            NewMatch(
                settings=MatchSettings(length=5, crawford=True, jacoby=False),
                opponent=AgainstBot(bot_id=BOT),
            ),
        ),
        (
            '{"opponent": "hot_seat", "format": {"type": "match", "length": 1}, '
            '"difficulty": null}',
            NewMatch(
                settings=MatchSettings(length=1, crawford=True, jacoby=False),
                opponent=HotSeat(),
            ),
        ),
        (
            '{"opponent": "random", "format": {"type": "money", "jacoby": true}, '
            '"difficulty": null}',
            NewMatch(
                settings=MatchSettings(length=None, crawford=False, jacoby=True),
                opponent=AgainstBot(bot_id=BOT),
            ),
        ),
        (
            '{"opponent": "hot_seat", "format": {"type": "money", "jacoby": false}, '
            '"difficulty": null}',
            NewMatch(
                settings=MatchSettings(length=None, crawford=False, jacoby=False),
                opponent=HotSeat(),
            ),
        ),
    ],
)
def test_a_match_request_becomes_the_new_match_it_asks_for(
    body: str, expected: NewMatch
) -> None:
    request = wire.CreateMatchRequest.model_validate_json(body)

    assert new_match(request, random_bot_id=BOT) == expected


def test_the_opponent_is_hot_seat_the_legacy_random_or_a_bot_by_its_id() -> None:
    match_format = wire.MatchToPoints(type="match", length=3)
    opponents = {
        opponent: new_match(
            wire.CreateMatchRequest(
                opponent=opponent, format=match_format, difficulty=None
            ),
            random_bot_id=BOT,
        ).opponent
        for opponent in ("random", "hot_seat", "bot-td-1ply")
    }

    assert opponents == {
        "random": AgainstBot(bot_id=BOT),
        "hot_seat": HotSeat(),
        "bot-td-1ply": AgainstBot(bot_id=UserId("bot-td-1ply")),
    }


def test_the_difficulty_goes_to_the_bot_and_hot_seat_has_none() -> None:
    match_format = wire.MatchToPoints(type="match", length=3)

    def opponent(name: str) -> object:
        request = wire.CreateMatchRequest(
            opponent=name, format=match_format, difficulty="hard"
        )
        return new_match(request, random_bot_id=BOT).opponent

    assert opponent("bot-claude-opus-5-5") == AgainstBot(
        bot_id=UserId("bot-claude-opus-5-5"), difficulty="hard"
    )
    assert opponent("random") == AgainstBot(bot_id=BOT, difficulty="hard")
    assert opponent("hot_seat") == HotSeat()


def test_a_wire_response_writes_the_model_as_the_protocol_writes_it() -> None:
    body = wire.UserView(id="user-1", display_name="Guest ER-1", kind="guest")

    response = wire_response(body, status_code=201, headers={"Location": "/here"})

    assert response.status_code == 201
    assert response.body == body.model_dump_json().encode()
    assert response.headers["content-type"] == JSON_MEDIA_TYPE == "application/json"
    assert response.headers["location"] == "/here"


def test_a_wire_response_answers_200_by_default() -> None:
    assert wire_response(wire.HealthResponse(status="ok")).status_code == 200


# ------------------------------------------------------------------------- history

ALICE_VIEW = wire.UserView(id="alice", display_name="Alice", kind="guest")
RANDOM_VIEW = wire.UserView(id="bot-random", display_name="Bot-Random", kind="bot")


def a_summary(
    sides: frozenset[Side], state: MatchState, *, updated: timedelta = timedelta(0)
) -> MatchSummary:
    record = MatchRecord(
        match_id=MatchId("m-1"),
        seats=Seats(white=ALICE.id, black=RANDOM.id),
        state=state,
        version=5,
        created_at=NOW,
        updated_at=NOW + updated,
    )
    return MatchSummary(
        entry=HistoryEntry.of(record),
        white=Player.of(ALICE),
        black=Player.of(RANDOM),
        sides=sides,
    )


def test_every_result_of_a_match_has_its_own_wire_name() -> None:
    assert set(MATCH_RESULTS) == set(MatchResult)
    assert sorted(MATCH_RESULTS.values()) == sorted(
        get_args(wire.MatchResult.__value__)
    )


def test_a_won_match_to_points_shows_its_opponent_score_winner_and_times() -> None:
    state = match_over()
    summary = a_summary(frozenset({Side.WHITE}), state, updated=timedelta(minutes=30))

    view = summary_view(summary)

    assert view == wire.MatchSummary(
        match_id="m-1",
        seats=wire.SeatsView(white=ALICE_VIEW, black=RANDOM_VIEW),
        opponent=RANDOM_VIEW,
        format=wire.MatchToPoints(type="match", length=5),
        score=wire.ScoreView(white=state.score.white, black=state.score.black),
        status="finished",
        winner="white",
        result="won",
        started_at=NOW,
        finished_at=NOW + timedelta(minutes=30),
    )


def test_a_hot_seat_money_session_in_progress_has_no_opponent_result_or_end() -> None:
    summary = a_summary(frozenset(Side), created(MONEY_JACOBY))

    view = summary_view(summary)

    assert view.opponent is None
    assert view.format == wire.MoneySession(type="money", jacoby=True)
    assert (view.status, view.winner, view.result, view.finished_at) == (
        "in_progress",
        None,
        None,
        None,
    )


def test_a_lost_match_shows_the_black_seat_s_side_of_it() -> None:
    summary = a_summary(frozenset({Side.BLACK}), match_over())

    view = summary_view(summary)

    assert (view.result, view.winner, view.opponent) == ("lost", "white", ALICE_VIEW)


def test_a_page_of_the_history_carries_the_opaque_cursor_of_the_next_page() -> None:
    summary = a_summary(frozenset({Side.WHITE}), created(THREE_POINTS))
    cursor = HistoryCursor(started_at=NOW, match_id=MatchId("m-1"))

    view = history_view(HistoryPage(matches=(summary,), next_cursor=cursor))
    last = history_view(HistoryPage(matches=(), next_cursor=None))

    assert view.matches == (summary_view(summary),)
    assert view.next_cursor == encode_cursor(cursor)
    assert last == wire.MatchHistory(matches=(), next_cursor=None)


def test_a_replay_maps_each_frame_with_the_protocols_mapper() -> None:
    opening = OpeningRolled(dice=Dice(6, 1), opener=Side.WHITE)
    state = run(created(), StartGame(opening=Dice(6, 1)))
    frame = FoldedEvent(
        recorded=RecordedEvent(seq=4, event=opening, cmd_id=None, recorded_at=NOW),
        state=state,
    )
    replay = MatchReplay(
        match_id=MatchId("m-1"),
        white=Player.of(ALICE),
        black=Player.of(RANDOM),
        state=turn_start(),
        version=9,
        frames=(frame,),
        next_after=4,
        analysis={},
    )

    view = replay_view(replay)

    assert view == wire.MatchReplay(
        match_id="m-1",
        seats=wire.SeatsView(white=ALICE_VIEW, black=RANDOM_VIEW),
        settings=wire.settings_view(turn_start().settings),
        status="in_progress",
        version=9,
        frames=(wire.replay_frame(4, opening, state),),
        next_after=4,
    )
    assert view.frames[0].analysis is None


def a_line(seq: int = 4, kind: str = "comment") -> Commentary:
    return Commentary(
        seq=seq,
        author=BOT,
        side=Side.BLACK,
        kind=kind,  # type: ignore[arg-type]
        text="Making my five-point.",
    )


@pytest.mark.parametrize("kind", ["comment", "analysis", "notice"])
def test_a_line_of_commentary_is_written_as_the_wire_names_it(kind: str) -> None:
    (view,) = commentary_views([a_line(kind=kind)])

    assert view == wire.CommentaryView(
        seq=4,
        author="bot-random",
        side="black",
        kind=kind,  # type: ignore[arg-type]
        text="Making my five-point.",
    )


def test_commentary_is_written_in_the_order_it_is_given_and_none_is_empty() -> None:
    views = commentary_views([a_line(3), a_line(5), a_line(5, "notice")])

    assert [(view.seq, view.kind) for view in views] == [
        (3, "comment"),
        (5, "comment"),
        (5, "notice"),
    ]
    assert commentary_views(()) == ()


def test_a_replay_frame_carries_what_the_bots_said_with_its_event() -> None:
    opening = OpeningRolled(dice=Dice(6, 1), opener=Side.WHITE)
    state = run(created(), StartGame(opening=Dice(6, 1)))
    said = a_line()
    frame = FoldedEvent(
        recorded=RecordedEvent(
            seq=4, event=opening, cmd_id=None, recorded_at=NOW, commentary=(said,)
        ),
        state=state,
    )
    replay = MatchReplay(
        match_id=MatchId("m-1"),
        white=Player.of(ALICE),
        black=Player.of(RANDOM),
        state=turn_start(),
        version=9,
        frames=(frame,),
        next_after=4,
        analysis={},
    )

    view = replay_view(replay)

    assert view.frames[0].commentary == commentary_views([said])
    assert view.frames[0] == wire.replay_frame(
        4, opening, state, None, commentary_views([said])
    )


def test_a_replay_of_a_finished_match_says_so() -> None:
    replay = MatchReplay(
        match_id=MatchId("m-1"),
        white=Player.of(ALICE),
        black=Player.of(RANDOM),
        state=match_over(),
        version=9,
        frames=(),
        next_after=None,
        analysis={},
    )

    assert replay_view(replay).status == "finished"


def test_a_frame_carries_the_analysis_of_its_seq_in_the_wire_s_shape() -> None:
    opening = OpeningRolled(dice=Dice(6, 1), opener=Side.WHITE)
    state = run(created(), StartGame(opening=Dice(6, 1)))
    frames = tuple(
        FoldedEvent(
            recorded=RecordedEvent(
                seq=seq, event=opening, cmd_id=None, recorded_at=NOW
            ),
            state=state,
        )
        for seq in (4, 5)
    )
    analysis = PositionAnalysis(
        white=SideChances(win=0.625, gammon=0.25, backgammon=0.0, equity=0.5),
        black=SideChances(win=0.375, gammon=0.125, backgammon=0.0, equity=-0.5),
    )
    replay = MatchReplay(
        match_id=MatchId("m-1"),
        white=Player.of(ALICE),
        black=Player.of(RANDOM),
        state=turn_start(),
        version=9,
        frames=frames,
        next_after=5,
        analysis={5: analysis},
    )

    first, second = replay_view(replay).frames

    assert first.analysis is None
    assert second.analysis == wire.PositionAnalysis(
        white=wire.SideChances(win=0.625, gammon=0.25, backgammon=0.0, equity=0.5),
        black=wire.SideChances(win=0.375, gammon=0.125, backgammon=0.0, equity=-0.5),
    )
    assert analysis_view(analysis) == second.analysis


def test_the_catalogue_view_keeps_the_order_and_writes_each_rating_or_null() -> None:
    rating = BotRating(
        fibs_rating=2067.81,
        matches_played=500,
        matches_won=412,
        vs_pubeval=PubEvalRecord(
            games=1000, points_per_game=0.512, low=0.431, high=0.593
        ),
    )
    yardstick = BotRating(
        fibs_rating=1381.9, matches_played=500, matches_won=215, vs_pubeval=None
    )
    run = RatingsRun(
        as_of=date(2026, 12, 25),
        match_length=5,
        matches=1500,
        matches_per_pair=100,
        cube=True,
    )
    bots = (
        CatalogueBot(
            id=UserId("bot-random"),
            display_name="Random",
            summary="Plays at random.",
            rung=1,
            available=True,
        ),
        CatalogueBot(
            id=UserId("bot-pubeval"),
            display_name="PubEval",
            summary="The yardstick.",
            rung=2,
            available=True,
            rating=yardstick,
        ),
        CatalogueBot(
            id=UserId("bot-td-1ply"),
            display_name="TD 1-ply",
            summary="Looks one roll ahead.",
            rung=3,
            available=False,
            rating=rating,
            commentary="analysis",
        ),
        CatalogueBot(
            id=UserId("bot-claude-opus-5-5"),
            display_name="Claude Opus 5.5",
            summary="Says why.",
            rung=4,
            available=True,
            commentary="comment",
        ),
    )

    view = catalogue_view(CatalogueListing(bots=bots, ratings_run=run))

    assert [(bot.id, bot.rung, bot.available) for bot in view.bots] == [
        ("bot-random", 1, True),
        ("bot-pubeval", 2, True),
        ("bot-td-1ply", 3, False),
        ("bot-claude-opus-5-5", 4, True),
    ]
    assert [bot.commentary for bot in view.bots] == [
        "none",
        "none",
        "analysis",
        "comment",
    ]
    assert view.bots[0].rating is None
    assert view.bots[1].rating == wire.BotRating(
        fibs_rating=1381.9, matches_played=500, matches_won=215, vs_pubeval=None
    )
    assert view.bots[2].rating == wire.BotRating(
        fibs_rating=2067.81,
        matches_played=500,
        matches_won=412,
        vs_pubeval=wire.PubEvalRecord(
            games=1000, points_per_game=0.512, low=0.431, high=0.593
        ),
    )
    assert view.ratings_run == wire.RatingsRun(
        as_of=date(2026, 12, 25),
        match_length=5,
        matches=1500,
        matches_per_pair=100,
        cube=True,
    )


def test_the_catalogue_view_of_no_report_has_no_run() -> None:
    view = catalogue_view(CatalogueListing(bots=(), ratings_run=None))

    assert view == wire.BotCatalogue(bots=(), ratings_run=None)
