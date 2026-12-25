"""The views a model reads, translated from the platform's wire models (BG-61)."""

import pytest
from mcp_builders import (
    MATCH,
    OPENING_PLAYS,
    decision,
    detail,
    page,
    state,
    summary,
)

from backgammon_mcp.describe import (
    TOOL_FOR,
    format_of,
    format_of_match,
    legal_plays_of,
    match_list_of,
    opposite,
    owed_of,
    state_of,
    why_no_double,
)
from backgammon_mcp.views import PointView
from backgammon_protocol import (
    COMMAND_TYPES,
    MatchToPoints,
    MoneySession,
    SettingsView,
)


def test_the_opening_position_is_seen_on_the_bots_own_numbering() -> None:
    board = state_of(detail("turn")).board

    assert board is not None
    assert board.points == (
        PointView(point=24, owner="you", checkers=2),
        PointView(point=19, owner="opponent", checkers=5),
        PointView(point=17, owner="opponent", checkers=3),
        PointView(point=13, owner="you", checkers=5),
        PointView(point=12, owner="opponent", checkers=5),
        PointView(point=8, owner="you", checkers=3),
        PointView(point=6, owner="you", checkers=5),
        PointView(point=1, owner="opponent", checkers=2),
    )
    assert board.pips.you == board.pips.opponent == 167
    assert (board.bar.you, board.borne_off.you) == (0, 0)


def test_the_bot_playing_black_sees_the_same_numbering() -> None:
    mine = {24: 1, 5: 2}
    theirs = {24: 2, 12: 1}
    seen = state_of(
        detail(
            "turn",
            side="black",
            view=state("turn_start", side="black", mine=mine, theirs=theirs),
        )
    )

    assert seen.board is not None
    assert [(p.point, p.owner, p.checkers) for p in seen.board.points] == [
        (24, "you", 1),
        (13, "opponent", 1),
        (5, "you", 2),
        (1, "opponent", 2),
    ]


def test_the_bar_the_tray_and_the_pips_are_counted_for_each_player() -> None:
    position = state(
        "turn_start",
        mine={6: 2},
        theirs={19: 1},
        my_bar=1,
        their_bar=2,
        my_off=12,
        their_off=11,
    )

    board = state_of(detail("turn", view=position)).board

    assert board is not None
    assert (board.bar.you, board.bar.opponent) == (1, 2)
    assert (board.borne_off.you, board.borne_off.opponent) == (12, 11)
    assert board.pips.you == 2 * 6 + 25
    assert board.pips.opponent == 19 + 2 * 25


def test_the_dice_the_cube_and_who_is_on_turn_are_from_the_bots_seat() -> None:
    position = state(
        "awaiting_play",
        side="black",
        turn="white",
        dice=(4, 4),
        cube=4,
        cube_owner="them",
    )

    board = state_of(detail("play", side="black", view=position)).board

    assert board is not None
    assert board.on_turn == "opponent"
    assert board.dice == (4, 4)
    assert (board.cube.value, board.cube.owner) == (4, "opponent")
    assert board.position_id == "4HPwATDgc/ABMA"


def test_a_cube_in_the_middle_has_no_owner() -> None:
    board = state_of(detail("turn")).board

    assert board is not None
    assert board.cube.owner is None


def test_the_score_is_the_bots_first_whatever_its_side() -> None:
    seen = state_of(
        detail(
            "turn",
            side="black",
            view=state("turn_start", side="black", score=(2, 1)),
        )
    )

    assert (seen.score.you, seen.score.opponent) == (2, 1)
    assert seen.side == "black"
    assert seen.opponent == "Random"


def test_a_match_that_has_no_game_yet_has_no_board() -> None:
    seen = state_of(detail("next_game", view=state("game_over", game=False)))

    assert seen.board is None
    assert seen.game_number == 0


def test_what_is_owed_comes_with_its_tools_and_its_number() -> None:
    seen = state_of(detail("play", turn_id=7))

    assert seen.owed is not None
    assert (seen.owed.kind, seen.owed.turn_id) == ("play", 7)
    assert seen.owed.tools == ("make_play", "offer_resignation")
    assert seen.owed.legal_plays == len(OPENING_PLAYS)


def test_a_match_the_opponent_is_to_move_in_owes_nothing() -> None:
    seen = state_of(detail(None))

    assert seen.owed is None
    assert seen.status == "in_progress"
    assert seen.result is None
    assert seen.board is not None
    assert seen.board.on_turn == "opponent"


@pytest.mark.parametrize(("won", "result"), [(True, "won"), (False, "lost")])
def test_a_finished_match_says_how_it_ended_for_the_bot(won: bool, result: str) -> None:
    seen = state_of(detail("over", won=won))

    assert (seen.status, seen.result, seen.phase) == ("finished", result, "match_over")
    assert seen.owed is None


def test_a_pending_resignation_names_its_level() -> None:
    position = state("resign_offered", resignation="gammon")

    assert state_of(detail("resignation", view=position)).resignation == "gammon"


def test_every_command_of_the_bot_api_has_a_tool() -> None:
    assert set(TOOL_FOR) == set(COMMAND_TYPES)
    assert len(set(TOOL_FOR.values())) == len(COMMAND_TYPES)


@pytest.mark.parametrize(
    ("kind", "tools"),
    [
        ("turn", ("roll_dice", "offer_double", "offer_resignation")),
        ("double", ("respond_to_double",)),
        ("resignation", ("respond_to_resignation",)),
        ("next_game", ("ready_for_next_game",)),
    ],
)
def test_each_kind_of_decision_lists_the_tools_that_answer_it(
    kind: str, tools: tuple[str, ...]
) -> None:
    owed = owed_of(decision(kind))

    assert owed.tools == tools
    assert owed.legal_plays is None


def test_the_legal_plays_are_numbered_with_their_notation_and_the_roll() -> None:
    listed = legal_plays_of(decision("play", turn_id=5))

    assert (listed.match_id, listed.turn_id, listed.dice) == (MATCH, 5, (6, 1))
    assert [(p.id, p.notation) for p in listed.plays] == [
        (0, "24/18 18/17"),
        (1, "13/7 8/7"),
        (2, "24/18 6/5"),
    ]


def test_a_matches_line_is_from_the_bots_seat() -> None:
    listing = match_list_of(
        page(
            summary("m-2", side="black", owes=True),
            summary("m-1", over=True, won=False),
            next_cursor="abc",
        )
    )

    first, second = listing.matches
    assert (first.match_id, first.opponent, first.status) == (
        "m-2",
        "Random",
        "in_progress",
    )
    assert first.your_turn is True
    assert (first.score.you, first.score.opponent) == (0, 1)
    assert first.format == "match to 3 points"
    assert (second.status, second.result, second.your_turn) == (
        "finished",
        "lost",
        False,
    )
    assert listing.next_cursor == "abc"


def test_a_format_is_said_in_words() -> None:
    assert format_of_match(MatchToPoints(type="match", length=5)) == (
        "match to 5 points"
    )
    assert format_of_match(MatchToPoints(type="match", length=1)) == "match to 1 point"
    assert format_of_match(MoneySession(type="money", jacoby=True)) == (
        "money session (Jacoby rule)"
    )
    assert format_of_match(MoneySession(type="money", jacoby=False)) == (
        "money session (no Jacoby rule)"
    )


@pytest.mark.parametrize(
    ("length", "crawford", "jacoby", "words"),
    [
        (3, True, False, "match to 3 points (Crawford rule)"),
        (1, True, False, "match to 1 point (Crawford rule)"),
        (3, False, False, "match to 3 points (no Crawford rule)"),
        (None, False, True, "money session (Jacoby rule)"),
        (None, False, False, "money session (no Jacoby rule)"),
    ],
)
def test_the_settings_of_a_match_are_said_in_words(
    length: int | None, crawford: bool, jacoby: bool, words: str
) -> None:
    settings = SettingsView(
        length=length, crawford=crawford, jacoby=jacoby, max_cube=64, variant="standard"
    )

    assert format_of(settings) == words


def test_the_other_side_of_a_side() -> None:
    assert (opposite("white"), opposite("black")) == ("black", "white")


@pytest.mark.parametrize(
    ("kind", "position", "words"),
    [
        ("play", state("awaiting_play", dice=(6, 1)), "start of your turn"),
        ("turn", state("turn_start", max_cube=1), "doubling is off"),
        ("turn", state("turn_start", crawford="crawford"), "Crawford game"),
        ("turn", state("turn_start", cube=2, cube_owner="them"), "opponent owns"),
        ("turn", state("turn_start", cube=64, cube_owner="me"), "limit of 64"),
        ("turn", state("turn_start", game=False), "does not allow"),
        ("turn", state("turn_start"), "does not allow"),
    ],
)
def test_a_missing_double_is_explained_from_the_state(
    kind: str, position: dict[str, object], words: str
) -> None:
    assert words in why_no_double(decision(kind, view=position))
