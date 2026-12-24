"""A stateful Hypothesis test that plays whole matches through the decider.

The machine plays match after match. Each step creates a match when there is none or
the last one is over, or runs one valid command of the current phase. Hypothesis is
the dice source: every die is a draw, so a failure replays from its seed and shrinks
to simpler dice. The settings favour short matches and small variants, so that games
and matches finish within the steps; standard backgammon is drawn too.

After every command the machine checks:

- that the command, its events and the phase they lead to are a row of the
  transition table;
- the rules, against a shadow model that states them independently: the opening
  roll, game numbers and Crawford games, when a turn passes, the canonical play of
  each play id, the cube after a take, the points of every game and the end of the
  match;
- the invariants: scores never decrease, the cube stays a power of two within the
  maximum, dice are on the board exactly while a play is awaited or a resignation
  offered after rolling is pending, and a match is over exactly when a side reaches
  its length or someone forfeits;
- the refusals: every command the phase does not accept, the wrong side, unknown
  play ids and an unavailable cube;
- the GNU Backgammon IDs (spec BG-11, M005): during a game, the Position ID and the
  Match ID give the state back exactly; between games and once the match is over,
  they give back all but the Crawford status, the phase and the winner, which the
  format cannot always hold.

When a match ends, and at teardown, folding its whole log from the start, or from a
snapshot halfway through, must give the live state (ADR-004).
"""

from dataclasses import replace
from typing import Final

from hypothesis import HealthCheck, event, settings
from hypothesis import strategies as st
from hypothesis.stateful import (
    RuleBasedStateMachine,
    invariant,
    rule,
    run_state_machine_as_test,
)
from match_builders import ALICE, BOB, DECIDER, plausible, row_of, through_the_ids
from strategies import sides, spread

from backgammon_engine.board import Board, starting_board
from backgammon_engine.cube import Cube
from backgammon_engine.dice import DIE_FACES, Dice
from backgammon_engine.errors import (
    CrawfordCubeError,
    CubeLimitError,
    CubeOwnerError,
    CubeUnavailableError,
    UnknownPlayError,
    WrongPhaseError,
    WrongSideError,
)
from backgammon_engine.match.commands import (
    AcceptResignation,
    Command,
    CreateMatch,
    DropDouble,
    Forfeit,
    OfferDouble,
    OfferResignation,
    RejectResignation,
    Roll,
    StartGame,
    SubmitPlay,
    TakeDouble,
)
from backgammon_engine.match.events import (
    CubeTaken,
    DiceRolled,
    Event,
    GameStarted,
    GameWon,
    MatchCreated,
    MatchForfeited,
    MatchWon,
    OpeningRolled,
    PlayMade,
    ResignOffered,
    ResignRejected,
    TurnPassed,
)
from backgammon_engine.match.transitions import (
    TRANSITIONS,
    accepted_commands,
    command_name,
)
from backgammon_engine.movegen.fast import legal_plays
from backgammon_engine.movegen.graph import PlayId
from backgammon_engine.movegen.reference import apply_play
from backgammon_engine.play import Play
from backgammon_engine.points import BAR, OFF, POINTS, opposite
from backgammon_engine.side import Side
from backgammon_engine.state import (
    CrawfordStatus,
    MatchSettings,
    MatchState,
    Phase,
    Score,
    WinLevel,
)
from backgammon_engine.variants import STANDARD, Variant, VariantName

# --------------------------------------------------------------------- strategies


@st.composite
def small_variants(draw: st.DrawFn) -> Variant:
    """Draw a variant with 1 to 4 checkers a side, so that games end quickly.

    The checkers start on a few points; of two facing points (``p`` and ``25 - p``)
    only the first drawn is kept, so the sides never start on the same point.
    """
    checkers = draw(st.integers(min_value=1, max_value=4))
    drawn = draw(st.lists(st.sampled_from(POINTS), min_size=1, max_size=3, unique=True))
    kept: list[int] = []
    for point in drawn:
        if opposite(point) not in kept:
            kept.append(point)
    return Variant(
        name=VariantName("small"),
        start_layout=draw(spread(checkers, kept)),
        checkers_per_side=checkers,
    )


@st.composite
def match_settings(draw: st.DrawFn) -> MatchSettings:
    """Draw how a match is played: mostly short matches, sometimes money sessions."""
    variant = draw(st.one_of(small_variants(), small_variants(), st.just(STANDARD)))
    max_cube = draw(st.sampled_from((64, 64, 8, 4, 2, 1)))
    if draw(st.sampled_from(("match", "match", "match", "money"))) == "money":
        jacoby = draw(st.booleans())
        return MatchSettings(
            length=None,
            crawford=False,
            jacoby=jacoby,
            max_cube=max_cube,
            variant=variant,
        )
    length = draw(st.sampled_from((3, 1, 2, 4, 5)))
    crawford = draw(st.sampled_from((True, True, False)))
    return MatchSettings(
        length=length,
        crawford=crawford,
        jacoby=False,
        max_cube=max_cube,
        variant=variant,
    )


ROLLS: Final = tuple(
    sorted(
        (Dice(first, second) for first in DIE_FACES for second in DIE_FACES),
        key=lambda dice: dice.first == dice.second,
    )
)
"""The 36 rolls, each once, the doubles last: Hypothesis tends to repeat the faces it
draws, which would make doubles and tied opening rolls far more common than 1 in 6."""

rolls = st.sampled_from(ROLLS)

TURN_CHOICES: Final = ("roll",) * 60 + ("double",) * 10 + ("resign",) * 3 + ("forfeit",)
PLAY_CHOICES: Final = ("play",) * 120 + ("resign",) * 3 + ("forfeit",)
OPENING_CHOICES: Final = ("start",) * 60 + ("forfeit",)
ANSWER_CHOICES: Final = ("yes",) * 20 + ("no",) * 20 + ("forfeit",)


def cube_available(state: MatchState, side: Side) -> bool:
    """Whether ``side``, on turn, may double: the shadow model's cube rule."""
    assert state.game is not None
    cube = state.game.cube
    return (
        state.crawford is not CrawfordStatus.CRAWFORD
        and cube.owner in (None, side)
        and 2 * cube.value <= state.settings.max_cube
    )


def draw_command(data: st.DataObject, state: MatchState) -> Command:
    """Draw a valid command of the current phase, with weights per phase."""
    if state.phase is Phase.GAME_OVER:
        if data.draw(st.sampled_from(OPENING_CHOICES)) == "forfeit":
            return Forfeit(side=data.draw(sides))
        return StartGame(opening=data.draw(rolls))
    if state.phase is Phase.TURN_START:
        return draw_turn(data, state)
    if state.phase is Phase.AWAITING_PLAY:
        return draw_play(data, state)
    return draw_answer(data, state)


def draw_turn(data: st.DataObject, state: MatchState) -> Command:
    """Mostly roll; sometimes double (when the cube is available) or resign."""
    assert state.game is not None
    turn = state.game.turn
    choice = data.draw(st.sampled_from(TURN_CHOICES))
    if choice == "double" and cube_available(state, turn):
        return OfferDouble(side=turn)
    if choice == "resign":
        return OfferResignation(side=turn, level=data.draw(st.sampled_from(WinLevel)))
    if choice == "forfeit":
        return Forfeit(side=data.draw(sides))
    return Roll(side=turn, dice=data.draw(rolls))


def draw_play(data: st.DataObject, state: MatchState) -> Command:
    """Mostly play one of the legal plays; sometimes resign after rolling."""
    assert state.game is not None
    assert state.game.dice is not None
    turn = state.game.turn
    choice = data.draw(st.sampled_from(PLAY_CHOICES))
    if choice == "resign":
        return OfferResignation(side=turn, level=data.draw(st.sampled_from(WinLevel)))
    if choice == "forfeit":
        return Forfeit(side=data.draw(sides))
    plays = legal_plays(state.game.board, turn, state.game.dice)
    play_id = data.draw(st.integers(min_value=0, max_value=len(plays) - 1))
    return SubmitPlay(side=turn, play_id=PlayId(play_id))


def draw_answer(data: st.DataObject, state: MatchState) -> Command:
    """Answer the pending double or resignation: yes or no, half of the time each."""
    assert state.game is not None
    answerer = state.game.turn.opponent
    choice = data.draw(st.sampled_from(ANSWER_CHOICES))
    if choice == "forfeit":
        return Forfeit(side=data.draw(sides))
    if state.phase is Phase.CUBE_OFFERED:
        if choice == "yes":
            return TakeDouble(side=answerer)
        return DropDouble(side=answerer)
    if choice == "yes":
        return AcceptResignation(side=answerer)
    return RejectResignation(side=answerer)


# --------------------------------------------------------------------- the model


def expected_level(board: Board, winner: Side) -> WinLevel:
    """The level of a win, from where the loser's checkers stand (PRD definitions)."""
    loser = board.counts(winner.opponent)
    if loser[OFF] > 0:
        return WinLevel.SINGLE
    behind = loser[BAR] + sum(loser[point] for point in range(19, 25))
    return WinLevel.BACKGAMMON if behind else WinLevel.GAMMON


def expected_points(settings: MatchSettings, cube: Cube, level: WinLevel) -> int:
    """The points of a win: the cube times 1, 2 or 3, or once under the Jacoby rule."""
    jacoby = settings.length is None and settings.jacoby and cube.owner is None
    multiplier = {WinLevel.SINGLE: 1, WinLevel.GAMMON: 2, WinLevel.BACKGAMMON: 3}
    return cube.value * (1 if jacoby else multiplier[level])


ROWS: Final = {row: number for number, row in enumerate(TRANSITIONS, start=1)}

IN_GAME: Final = frozenset(
    {Phase.TURN_START, Phase.AWAITING_PLAY, Phase.CUBE_OFFERED, Phase.RESIGN_OFFERED}
)
"""The phases of a game in play, whose states the GNU Backgammon IDs keep whole."""


class MatchMachine(RuleBasedStateMachine):
    """Plays matches through the decider and checks them against a shadow model."""

    def __init__(self) -> None:
        super().__init__()
        self.state: MatchState | None = None
        self.log: list[Event] = []
        self.previous = Score()
        self.crawford_started = False
        self.forfeited = False
        self.offered_after_rolling = False

    # ----------------------------------------------------------------- the rule

    @rule(data=st.data())
    def step(self, data: st.DataObject) -> None:
        """Create a match if there is none to play, else run one valid command."""
        if self.state is None or self.state.phase is Phase.MATCH_OVER:
            self.check_fold()
            settings = data.draw(match_settings())
            self.state = None
            self.log = []
            self.previous = Score()
            self.crawford_started = False
            self.forfeited = False
            self.execute(CreateMatch(settings=settings, white=ALICE, black=BOB))
            event("settings: money" if settings.length is None else "settings: match")
            return
        self.execute(draw_command(data, self.state))

    def execute(self, command: Command) -> None:
        """Decide and fold ``command``; check it against the table and the model."""
        before = self.state
        events = DECIDER.decide(before, command)
        after = DECIDER.fold(events, before)
        assert after is not None
        row = row_of(before, command, events, after)
        event(f"row {ROWS[row]:02}: {command_name(row.command)} {row.case}".strip())
        self.check_rules(before, command, events, after)
        self.previous = Score() if before is None else before.score
        self.log += events
        self.state = after

    # ----------------------------------------------------------------- the rules

    def check_rules(
        self,
        before: MatchState | None,
        command: Command,
        events: tuple[Event, ...],
        after: MatchState,
    ) -> None:
        """Check every event against the shadow model's rules."""
        for caused in events:
            match caused:
                case MatchCreated():
                    assert isinstance(command, CreateMatch)
                    assert caused.settings == command.settings
                case OpeningRolled():
                    assert isinstance(command, StartGame)
                    self.check_opening(command, caused)
                case GameStarted():
                    assert before is not None
                    self.check_game_started(before, caused)
                case DiceRolled():
                    assert isinstance(command, Roll)
                    assert caused == DiceRolled(side=command.side, dice=command.dice)
                case PlayMade():
                    assert before is not None
                    assert isinstance(command, SubmitPlay)
                    self.check_play(before, command, caused)
                case GameWon():
                    assert before is not None
                    self.check_game_won(before, command, events, caused)
                case ResignOffered():
                    assert before is not None
                    self.offered_after_rolling = before.phase is Phase.AWAITING_PLAY
                case MatchForfeited():
                    assert isinstance(command, Forfeit)
                    assert caused.side is command.side
                    assert after.winner is command.side.opponent
                    self.forfeited = True
                case _:
                    pass
        self.check_turn_passes(before, command, events, after)
        self.check_answers(before, events, after)
        self.check_match_won(before, events, after)

    def check_opening(self, command: StartGame, caused: OpeningRolled) -> None:
        dice = command.opening
        higher = (
            None
            if dice.first == dice.second
            else Side.WHITE
            if dice.first > dice.second
            else Side.BLACK
        )
        assert caused == OpeningRolled(dice=dice, opener=higher)

    def check_game_started(self, before: MatchState, caused: GameStarted) -> None:
        settings = before.settings
        length = settings.length
        at_match_point = (
            settings.crawford
            and length is not None
            and length > 1
            and max(before.score.white, before.score.black) == length - 1
        )
        if not at_match_point:
            expected = CrawfordStatus.NONE
        elif self.crawford_started:
            expected = CrawfordStatus.POST_CRAWFORD
            event("a post-Crawford game")
        else:
            expected = CrawfordStatus.CRAWFORD
            self.crawford_started = True
            event("a Crawford game")
        assert caused == GameStarted(
            number=before.game_number + 1, score=before.score, crawford=expected
        )

    def check_play(
        self, before: MatchState, command: SubmitPlay, caused: PlayMade
    ) -> None:
        assert before.game is not None
        assert before.game.dice is not None
        plays = legal_plays(before.game.board, command.side, before.game.dice)
        assert caused == PlayMade(side=command.side, play=plays[command.play_id])

    def check_game_won(
        self,
        before: MatchState,
        command: Command,
        events: tuple[Event, ...],
        won: GameWon,
    ) -> None:
        game = before.game
        assert game is not None
        match command:
            case SubmitPlay():
                assert game.dice is not None
                play = next(e.play for e in events if isinstance(e, PlayMade))
                board = apply_play(game.board, command.side, play)
                assert (
                    board.counts(command.side)[OFF] == board.variant.checkers_per_side
                )
                winner, level = command.side, expected_level(board, command.side)
            case DropDouble():
                winner, level = game.turn, WinLevel.SINGLE
            case AcceptResignation():
                assert before.resignation is not None
                winner, level = command.side, before.resignation
            case _:
                raise AssertionError(command)
        points = expected_points(before.settings, game.cube, level)
        assert won == GameWon(winner=winner, level=level, points=points)
        event(f"a game won: {level.value}")

    def check_turn_passes(
        self,
        before: MatchState | None,
        command: Command,
        events: tuple[Event, ...],
        after: MatchState,
    ) -> None:
        """A turn passes exactly when the roll, or the opening roll, allows no move."""
        passed = any(isinstance(caused, TurnPassed) for caused in events)
        match command:
            case Roll():
                assert before is not None
                assert before.game is not None
                board, side, dice = before.game.board, command.side, command.dice
            case StartGame() if command.opening.first != command.opening.second:
                board = starting_board(after.settings.variant)
                dice = command.opening
                side = Side.WHITE if dice.first > dice.second else Side.BLACK
            case _:
                assert not passed
                return
        assert passed == (legal_plays(board, side, dice) == (Play(),))
        if passed:
            event("a turn passed")

    def check_answers(
        self, before: MatchState | None, events: tuple[Event, ...], after: MatchState
    ) -> None:
        """A take doubles the cube for the taker; a rejection resumes the turn."""
        for caused in events:
            if isinstance(caused, CubeTaken):
                assert before is not None
                assert before.game is not None
                assert after.game is not None
                value = 2 * before.game.cube.value
                assert after.game.cube == Cube(value=value, owner=caused.side)
            if isinstance(caused, ResignRejected):
                assert before is not None
                assert before.game is not None
                assert after.game is not None
                assert after.game.dice == before.game.dice
                resumed = (
                    Phase.AWAITING_PLAY
                    if self.offered_after_rolling
                    else (Phase.TURN_START)
                )
                assert after.phase is resumed

    def check_match_won(
        self, before: MatchState | None, events: tuple[Event, ...], after: MatchState
    ) -> None:
        """A match is won exactly when a game takes a side to the match's length."""
        length = after.settings.length
        won = [caused for caused in events if isinstance(caused, GameWon)]
        match_won = [caused for caused in events if isinstance(caused, MatchWon)]
        if not won:
            assert not match_won
            return
        assert before is not None
        reaches = length is not None and (
            before.score.of(won[0].winner) + won[0].points >= length
        )
        assert match_won == ([MatchWon(winner=won[0].winner)] if reaches else [])
        if reaches:
            event("a match won")

    # ----------------------------------------------------------------- invariants

    @invariant()
    def scores_never_decrease(self) -> None:
        if self.state is not None:
            assert self.state.score.white >= self.previous.white
            assert self.state.score.black >= self.previous.black

    @invariant()
    def the_cube_is_a_power_of_two_within_the_maximum(self) -> None:
        if self.state is None or self.state.game is None:
            return
        cube = self.state.game.cube
        assert cube.value.bit_count() == 1
        assert cube.value <= self.state.settings.max_cube
        assert cube.owner is not None or cube.value == 1
        if self.state.crawford is CrawfordStatus.CRAWFORD:
            assert cube == Cube()

    @invariant()
    def dice_are_on_the_board_exactly_while_they_are_to_be_played(self) -> None:
        if self.state is None or self.state.game is None:
            return
        has_dice = self.state.game.dice is not None
        if self.state.phase is Phase.RESIGN_OFFERED:
            assert has_dice == self.offered_after_rolling
        else:
            assert has_dice == (self.state.phase is Phase.AWAITING_PLAY)

    @invariant()
    def a_match_is_over_exactly_when_a_side_reaches_its_length(self) -> None:
        if self.state is None:
            return
        length = self.state.settings.length
        top = max(self.state.score.white, self.state.score.black)
        reached = length is not None and top >= length
        over = self.state.phase is Phase.MATCH_OVER
        assert over == (reached or self.forfeited)
        if over and not self.forfeited:
            assert self.state.winner is not None
            assert self.state.score.of(self.state.winner) == top

    @invariant()
    def the_gnubg_ids_give_the_state_back(self) -> None:
        if self.state is None:
            return
        decoded = through_the_ids(self.state)
        if self.state.phase in IN_GAME:
            assert decoded == self.state
            return
        event(f"ids between games: {'exact' if decoded == self.state else 'lossy'}")
        kept = replace(
            decoded,
            crawford=self.state.crawford,
            phase=self.state.phase,
            winner=self.state.winner,
        )
        assert kept == self.state

    @invariant()
    def refuses_what_the_rules_forbid(self) -> None:
        state = self.state
        phase = None if state is None else state.phase
        for row_kind in {row.command for row in TRANSITIONS}:
            command = plausible(row_kind, state)
            if row_kind not in accepted_commands(phase):
                self.refused(state, command, WrongPhaseError)
        if state is None or state.game is None:
            return
        self.refuses_the_wrong_side(state)
        if phase is Phase.AWAITING_PLAY:
            assert state.game.dice is not None
            count = len(legal_plays(state.game.board, state.game.turn, state.game.dice))
            for play_id in (-1, count):
                command = SubmitPlay(side=state.game.turn, play_id=PlayId(play_id))
                self.refused(state, command, UnknownPlayError)
        if phase is Phase.TURN_START and not cube_available(state, state.game.turn):
            self.refused(
                state, OfferDouble(side=state.game.turn), self.cube_error(state)
            )

    def refuses_the_wrong_side(self, state: MatchState) -> None:
        assert state.game is not None
        for kind in accepted_commands(state.phase) - {StartGame, Forfeit}:
            command = plausible(kind, state)
            assert not isinstance(command, (CreateMatch, StartGame))
            self.refused(
                state, replace(command, side=command.side.opponent), WrongSideError
            )

    @staticmethod
    def cube_error(state: MatchState) -> type[CubeUnavailableError]:
        assert state.game is not None
        cube = state.game.cube
        if state.crawford is CrawfordStatus.CRAWFORD:
            return CrawfordCubeError
        if cube.owner is not None and cube.owner is not state.game.turn:
            return CubeOwnerError
        return CubeLimitError

    @staticmethod
    def refused(
        state: MatchState | None, command: Command, error: type[Exception]
    ) -> None:
        try:
            DECIDER.decide(state, command)
        except error:
            return
        raise AssertionError(f"{command} was not refused with {error.__name__}")

    # ----------------------------------------------------------------- the fold

    def check_fold(self) -> None:
        """Folding the log from the start, or from a snapshot, gives the live state."""
        if self.state is None:
            return
        assert DECIDER.fold(self.log) == self.state
        half = max(1, len(self.log) // 2)
        snapshot = DECIDER.fold(self.log[:half])
        assert snapshot is not None
        assert DECIDER.fold(self.log[half:], snapshot) == self.state

    def teardown(self) -> None:
        self.check_fold()


PROFILE_EXAMPLES: Final = settings().max_examples
"""The active Hypothesis profile's examples per property (see ``conftest.py``)."""

MACHINE_SETTINGS: Final = settings(
    max_examples=max(25, PROFILE_EXAMPLES // 20),
    stateful_step_count=100,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
"""A twentieth of the profile's examples, of 100 steps each (spec BG-12 Q018)."""


def test_whole_matches_follow_the_rules() -> None:
    run_state_machine_as_test(MatchMachine, settings=MACHINE_SETTINGS)
