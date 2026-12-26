"""The decision vocabulary: kinds, actions, requests, decisions and their builders."""

from dataclasses import replace

import pytest
from ai_test_matches import (
    BLACK,
    MONEY,
    WHITE,
    SeededDice,
    awaiting_play,
    cube_offered,
    game_over,
    match_over,
    new_match,
    resign_offered,
    single_play,
    turn_start,
    turn_start_with,
)

from backgammon_ai.decisions import (
    Action,
    Comment,
    CommentKind,
    Decision,
    DecisionKind,
    DecisionRequest,
    check_decision,
    forced_decision,
    pending_decision,
    to_command,
)
from backgammon_ai.errors import InvalidDecisionError, InvalidRequestError
from backgammon_engine import (
    AcceptResignation,
    Command,
    CrawfordStatus,
    Cube,
    DropDouble,
    MatchSettings,
    MatchState,
    OfferDouble,
    Play,
    PlayId,
    RejectResignation,
    Roll,
    Score,
    Side,
    SubmitPlay,
    TakeDouble,
    legal_plays,
)

ROLL_ONLY = frozenset({Action.ROLL})
ROLL_OR_DOUBLE = frozenset({Action.ROLL, Action.DOUBLE})
PLAY = frozenset({Action.PLAY})
TAKE_OR_DROP = frozenset({Action.TAKE, Action.DROP})
ACCEPT_OR_REJECT = frozenset({Action.ACCEPT, Action.REJECT})

DOUBLING_OFF = MatchSettings(length=5, crawford=True, jacoby=False, max_cube=1)


def plays_of(state: MatchState) -> tuple[Play, ...]:
    """Return the legal plays of the roll a state awaits a play for."""
    assert state.game is not None
    assert state.game.dice is not None
    return legal_plays(state.game.board, state.game.turn, state.game.dice)


def a_play_request() -> DecisionRequest:
    """Return White's request to play its opening roll of 6-1."""
    state = awaiting_play()
    return DecisionRequest(state=state, options=PLAY, plays=plays_of(state))


# ------------------------------------------------------------- kinds and actions


def test_the_four_kinds_mirror_the_phases_that_await_a_seat() -> None:
    assert [(kind.name, kind.value) for kind in DecisionKind] == [
        ("ROLL", "roll"),
        ("PLAY", "play"),
        ("RESPOND_DOUBLE", "respond_double"),
        ("RESPOND_RESIGN", "respond_resign"),
    ]


def test_the_seven_actions_are_valued_by_their_lower_case_names() -> None:
    assert [(action.name, action.value) for action in Action] == [
        ("ROLL", "roll"),
        ("DOUBLE", "double"),
        ("PLAY", "play"),
        ("TAKE", "take"),
        ("DROP", "drop"),
        ("ACCEPT", "accept"),
        ("REJECT", "reject"),
    ]


@pytest.mark.parametrize(
    ("kind", "actions"),
    [
        (DecisionKind.ROLL, {Action.ROLL, Action.DOUBLE}),
        (DecisionKind.PLAY, {Action.PLAY}),
        (DecisionKind.RESPOND_DOUBLE, {Action.TAKE, Action.DROP}),
        (DecisionKind.RESPOND_RESIGN, {Action.ACCEPT, Action.REJECT}),
    ],
)
def test_each_kind_names_the_actions_that_answer_it(
    kind: DecisionKind, actions: set[Action]
) -> None:
    assert kind.actions == frozenset(actions)


def test_every_action_answers_exactly_one_kind() -> None:
    for action in Action:
        assert sum(action in kind.actions for kind in DecisionKind) == 1, action


# ------------------------------------------------------------- decisions


@pytest.mark.parametrize(
    "action", [action for action in Action if action is not Action.PLAY]
)
def test_a_decision_other_than_a_play_has_no_play_id(action: Action) -> None:
    decision = Decision(action=action)

    assert decision.play_id is None


def test_a_play_carries_the_id_of_its_play() -> None:
    assert Decision(action=Action.PLAY, play_id=PlayId(3)).play_id == 3


def test_play_id_zero_is_a_valid_id() -> None:
    assert Decision(action=Action.PLAY, play_id=PlayId(0)).play_id == 0


def test_a_play_without_a_play_id_is_refused() -> None:
    with pytest.raises(InvalidDecisionError, match="a play names its play id"):
        Decision(action=Action.PLAY)


@pytest.mark.parametrize(
    "action", [action for action in Action if action is not Action.PLAY]
)
def test_only_a_play_may_carry_a_play_id(action: Action) -> None:
    with pytest.raises(
        InvalidDecisionError, match=f"only a play has a play id, not {action.name}"
    ):
        Decision(action=action, play_id=PlayId(0))


def test_a_decision_says_nothing_unless_it_carries_a_comment() -> None:
    assert Decision(action=Action.ROLL).comment is None


@pytest.mark.parametrize("kind", ["comment", "analysis", "notice"])
def test_a_decision_may_carry_a_comment_of_any_kind(kind: CommentKind) -> None:
    said = Comment(kind=kind, text="A sound play.")

    decision = Decision(action=Action.PLAY, play_id=PlayId(1), comment=said)

    assert decision.comment == said
    assert decision.play_id == 1


def test_a_comment_does_not_change_what_a_decision_means() -> None:
    plain = Decision(action=Action.TAKE)
    said = replace(plain, comment=Comment(kind="comment", text="Easy take."))

    assert said.action is plain.action
    assert said != plain


def test_a_negative_play_id_is_refused() -> None:
    with pytest.raises(InvalidDecisionError, match="numbered from 0, not -1"):
        Decision(action=Action.PLAY, play_id=PlayId(-1))


# ------------------------------------------------------------- requests: the rules


def test_a_request_needs_a_game_in_progress() -> None:
    with pytest.raises(InvalidRequestError, match="needs a game in progress"):
        DecisionRequest(state=new_match(), options=ROLL_ONLY)


@pytest.mark.parametrize(
    ("state", "phase"),
    [
        pytest.param(game_over(), "GAME_OVER", id="between-games"),
        pytest.param(match_over(), "MATCH_OVER", id="match-over"),
    ],
)
def test_a_phase_that_awaits_no_seat_has_no_request(
    state: MatchState, phase: str
) -> None:
    with pytest.raises(
        InvalidRequestError, match=f"no seat owes a decision in {phase}"
    ):
        DecisionRequest(state=state, options=ROLL_ONLY)


@pytest.mark.parametrize(
    ("state", "options", "message"),
    [
        pytest.param(turn_start(), frozenset(), "always allows roll", id="nothing"),
        pytest.param(
            turn_start(), frozenset({Action.DOUBLE}), "always allows roll", id="no-roll"
        ),
        pytest.param(
            turn_start(),
            frozenset({Action.ROLL, Action.TAKE}),
            "is answered by roll or double, not by take",
            id="take-at-turn-start",
        ),
        pytest.param(
            cube_offered(),
            frozenset({Action.TAKE}),
            "always allows take and drop",
            id="take-only",
        ),
        pytest.param(
            resign_offered(),
            frozenset({Action.ACCEPT, Action.REJECT, Action.ROLL}),
            "is answered by accept or reject, not by roll",
            id="roll-on-an-offer",
        ),
    ],
)
def test_the_options_must_fit_the_kind_of_decision(
    state: MatchState, options: frozenset[Action], message: str
) -> None:
    with pytest.raises(InvalidRequestError, match=message):
        DecisionRequest(state=state, options=options)


def test_a_play_request_lists_the_plays_it_chooses_from() -> None:
    with pytest.raises(InvalidRequestError, match="lists the legal plays"):
        DecisionRequest(state=awaiting_play(), options=PLAY)


def test_only_a_play_request_lists_plays() -> None:
    plays = plays_of(awaiting_play())

    with pytest.raises(InvalidRequestError, match="this roll decision has 10"):
        DecisionRequest(state=turn_start(), options=ROLL_ONLY, plays=plays)


@pytest.mark.parametrize(
    ("state", "options"),
    [
        pytest.param(turn_start(), ROLL_ONLY, id="roll"),
        pytest.param(turn_start(), ROLL_OR_DOUBLE, id="roll-or-double"),
        pytest.param(cube_offered(), TAKE_OR_DROP, id="respond-double"),
        pytest.param(resign_offered(), ACCEPT_OR_REJECT, id="respond-resign"),
        pytest.param(
            resign_offered(after_rolling=True), ACCEPT_OR_REJECT, id="after-rolling"
        ),
    ],
)
def test_requests_that_fit_their_phase_are_accepted(
    state: MatchState, options: frozenset[Action]
) -> None:
    request = DecisionRequest(state=state, options=options)

    assert request.options == options
    assert request.plays == ()


# ------------------------------------------------------------- requests: the views


@pytest.mark.parametrize(
    ("request_", "kind", "side"),
    [
        pytest.param(
            DecisionRequest(state=turn_start(), options=ROLL_OR_DOUBLE),
            DecisionKind.ROLL,
            BLACK,
            id="roll",
        ),
        pytest.param(a_play_request(), DecisionKind.PLAY, WHITE, id="play"),
        pytest.param(
            DecisionRequest(state=cube_offered(), options=TAKE_OR_DROP),
            DecisionKind.RESPOND_DOUBLE,
            WHITE,
            id="respond-double",
        ),
        pytest.param(
            DecisionRequest(state=resign_offered(), options=ACCEPT_OR_REJECT),
            DecisionKind.RESPOND_RESIGN,
            WHITE,
            id="respond-resign",
        ),
    ],
)
def test_the_kind_and_the_side_come_from_the_match(
    request_: DecisionRequest, kind: DecisionKind, side: Side
) -> None:
    assert request_.kind is kind
    assert request_.side is side
    assert request_.game is request_.state.game


@pytest.mark.parametrize(
    ("options", "allowed"),
    [
        (ROLL_OR_DOUBLE, {Action.ROLL, Action.DOUBLE}),
        (ROLL_ONLY, {Action.ROLL}),
    ],
)
def test_a_request_allows_exactly_its_options(
    options: frozenset[Action], allowed: set[Action]
) -> None:
    request = DecisionRequest(state=turn_start(), options=options)

    for action in Action:
        if action is Action.PLAY:
            continue
        assert request.allows(Decision(action=action)) is (action in allowed), action


def test_a_play_request_allows_the_ids_of_its_plays_only() -> None:
    request = a_play_request()
    last = len(request.plays) - 1

    assert request.allows(Decision(action=Action.PLAY, play_id=PlayId(0)))
    assert request.allows(Decision(action=Action.PLAY, play_id=PlayId(last)))
    assert not request.allows(Decision(action=Action.PLAY, play_id=PlayId(last + 1)))
    assert not request.allows(Decision(action=Action.ROLL))


# ------------------------------------------------------------- pending decisions


@pytest.mark.parametrize(
    "state",
    [
        pytest.param(new_match(), id="no-game-yet"),
        pytest.param(game_over(), id="between-games"),
        pytest.param(match_over(), id="match-over"),
    ],
)
def test_no_request_is_pending_when_no_seat_owes_a_decision(state: MatchState) -> None:
    assert pending_decision(state) is None


@pytest.mark.parametrize(
    ("state", "kind", "side", "options"),
    [
        pytest.param(turn_start(), DecisionKind.ROLL, BLACK, ROLL_OR_DOUBLE, id="roll"),
        pytest.param(
            cube_offered(),
            DecisionKind.RESPOND_DOUBLE,
            WHITE,
            TAKE_OR_DROP,
            id="double",
        ),
        pytest.param(
            resign_offered(),
            DecisionKind.RESPOND_RESIGN,
            WHITE,
            ACCEPT_OR_REJECT,
            id="resign",
        ),
        pytest.param(
            resign_offered(after_rolling=True),
            DecisionKind.RESPOND_RESIGN,
            WHITE,
            ACCEPT_OR_REJECT,
            id="resign-after-rolling",
        ),
    ],
)
def test_each_phase_that_awaits_a_seat_gives_its_request(
    state: MatchState, kind: DecisionKind, side: Side, options: frozenset[Action]
) -> None:
    request = pending_decision(state)

    assert request is not None
    assert (request.kind, request.side, request.options) == (kind, side, options)
    assert request.state is state
    assert request.plays == ()


def test_a_play_request_lists_the_legal_plays_in_their_order() -> None:
    state = awaiting_play()

    request = pending_decision(state)

    assert request is not None
    assert request.kind is DecisionKind.PLAY
    assert request.options == PLAY
    assert request.plays == plays_of(state)
    assert len(request.plays) == 10


@pytest.mark.parametrize(
    "state",
    [
        pytest.param(turn_start_with(), id="centred"),
        pytest.param(
            turn_start_with(Cube(value=2, owner=WHITE)), id="owned-by-the-side"
        ),
        pytest.param(turn_start_with(settings=MONEY), id="money"),
        pytest.param(
            turn_start_with(Cube(value=16, owner=WHITE)), id="below-the-maximum"
        ),
    ],
)
def test_the_side_on_turn_may_double_when_the_cube_allows_it(state: MatchState) -> None:
    request = pending_decision(state)

    assert request is not None
    assert request.options == ROLL_OR_DOUBLE


def crawford_game() -> MatchState:
    """Return White's turn in the Crawford game of a 5-point match, White 4-0 up."""
    return replace(
        turn_start_with(), score=Score(white=4), crawford=CrawfordStatus.CRAWFORD
    )


@pytest.mark.parametrize(
    "state",
    [
        pytest.param(crawford_game(), id="crawford-game"),
        pytest.param(turn_start_with(Cube(value=2, owner=BLACK)), id="opponents-cube"),
        pytest.param(turn_start_with(Cube(value=64, owner=WHITE)), id="at-the-maximum"),
        pytest.param(
            turn_start_with(settings=DOUBLING_OFF),
            id="doubling-off",
        ),
    ],
)
def test_only_a_roll_is_allowed_when_the_cube_may_not_be_turned(
    state: MatchState,
) -> None:
    request = pending_decision(state)

    assert request is not None
    assert request.options == ROLL_ONLY


# ------------------------------------------------------------- forced decisions


def test_a_roll_without_a_double_is_forced() -> None:
    request = pending_decision(turn_start_with(Cube(value=2, owner=BLACK)))

    assert request is not None
    assert forced_decision(request) == Decision(action=Action.ROLL)


def test_a_roll_with_a_single_legal_play_forces_that_play() -> None:
    request = pending_decision(single_play())

    assert request is not None
    assert len(request.plays) == 1
    assert forced_decision(request) == Decision(action=Action.PLAY, play_id=PlayId(0))


@pytest.mark.parametrize(
    "state",
    [
        pytest.param(turn_start(), id="roll-or-double"),
        pytest.param(awaiting_play(), id="ten-plays"),
        pytest.param(cube_offered(), id="take-or-drop"),
        pytest.param(resign_offered(), id="accept-or-reject"),
    ],
)
def test_a_decision_with_a_choice_is_not_forced(state: MatchState) -> None:
    request = pending_decision(state)

    assert request is not None
    assert forced_decision(request) is None


# ------------------------------------------------------------- decisions as commands


def request_for(state: MatchState) -> DecisionRequest:
    """Return the request ``state`` awaits, which the test knows exists."""
    request = pending_decision(state)
    assert request is not None
    return request


@pytest.mark.parametrize(
    ("state", "decision", "command"),
    [
        pytest.param(
            turn_start(),
            Decision(action=Action.DOUBLE),
            OfferDouble(side=BLACK),
            id="double",
        ),
        pytest.param(
            awaiting_play(),
            Decision(action=Action.PLAY, play_id=PlayId(3)),
            SubmitPlay(side=WHITE, play_id=PlayId(3)),
            id="play",
        ),
        pytest.param(
            cube_offered(),
            Decision(action=Action.TAKE),
            TakeDouble(side=WHITE),
            id="take",
        ),
        pytest.param(
            cube_offered(),
            Decision(action=Action.DROP),
            DropDouble(side=WHITE),
            id="drop",
        ),
        pytest.param(
            resign_offered(),
            Decision(action=Action.ACCEPT),
            AcceptResignation(side=WHITE),
            id="accept",
        ),
        pytest.param(
            resign_offered(),
            Decision(action=Action.REJECT),
            RejectResignation(side=WHITE),
            id="reject",
        ),
    ],
)
def test_each_answer_becomes_its_command_from_the_side_that_owes_it(
    state: MatchState, decision: Decision, command: Command
) -> None:
    dice = SeededDice()

    assert to_command(request_for(state), decision, roll=dice.roll) == command
    assert dice.rolls == 0


def test_a_roll_draws_its_dice_from_the_source_once() -> None:
    dice = SeededDice(seed=7)
    expected = SeededDice(seed=7).roll()

    command = to_command(
        request_for(turn_start()), Decision(action=Action.ROLL), roll=dice.roll
    )

    assert command == Roll(side=BLACK, dice=expected)
    assert dice.rolls == 1


@pytest.mark.parametrize(
    ("state", "decision", "message"),
    [
        pytest.param(
            turn_start_with(Cube(value=2, owner=BLACK)),
            Decision(action=Action.DOUBLE),
            "a roll request allows roll; double is not one of them",
            id="double-not-allowed",
        ),
        pytest.param(
            cube_offered(),
            Decision(action=Action.ACCEPT),
            "allows take or drop; accept is not one of them",
            id="wrong-kind",
        ),
        pytest.param(
            awaiting_play(),
            Decision(action=Action.PLAY, play_id=PlayId(10)),
            "play id 10 names no play: the 10 plays are numbered 0 to 9",
            id="play-out-of-range",
        ),
    ],
)
def test_a_decision_the_request_does_not_allow_is_refused(
    state: MatchState, decision: Decision, message: str
) -> None:
    request = request_for(state)

    with pytest.raises(InvalidDecisionError, match=message):
        check_decision(request, decision)
    with pytest.raises(InvalidDecisionError, match=message):
        to_command(request, decision, roll=SeededDice().roll)


def test_an_allowed_decision_passes_the_check() -> None:
    request = request_for(awaiting_play())

    check_decision(request, Decision(action=Action.PLAY, play_id=PlayId(9)))
