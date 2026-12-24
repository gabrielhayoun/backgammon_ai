"""Matches, states and positions for the AI tests.

The tests import this module as ``ai_test_matches``: the root ``pyproject.toml`` puts
the AI's tests folder on pytest's ``pythonpath``, and the ``ai_test_`` prefix keeps
its name apart from the engine's helpers. Most states are reached the way the server
reaches them, by running commands through the decider from no match at all; a few
are built by hand, for positions an opening roll cannot reach quickly. Match-level
fields such as the score are then set with :func:`dataclasses.replace`.
"""

import random
from collections.abc import Mapping

from backgammon_ai.decisions import pending_decision, to_command
from backgammon_ai.policy import Policy, policy_decision
from backgammon_engine import (
    DIE_FACES,
    AcceptResignation,
    Board,
    Command,
    CreateMatch,
    Cube,
    Dice,
    Forfeit,
    GameState,
    MatchDecider,
    MatchSettings,
    MatchState,
    OfferDouble,
    OfferResignation,
    Phase,
    PlayId,
    Roll,
    SeatId,
    Side,
    StartGame,
    SubmitPlay,
    WinLevel,
    counts_from,
    starting_board,
)

DECIDER = MatchDecider()
"""The decider every AI test uses: it holds no state, so one serves all."""

WHITE = Side.WHITE
BLACK = Side.BLACK

FIVE_POINTS = MatchSettings(length=5, crawford=True, jacoby=False)
"""A 5-point match with the Crawford rule: the tests' usual match."""

ONE_POINT = MatchSettings(length=1, crawford=False, jacoby=False)
"""A 1-point match: a single game decides it."""

MONEY = MatchSettings(length=None, crawford=False, jacoby=False)
"""A money session without the Jacoby rule."""

JACOBY = MatchSettings(length=None, crawford=False, jacoby=True)
"""A money session with the Jacoby rule."""

OPENING = Dice(6, 1)
"""The opening roll most tests use: White wins it and plays 6-1 first."""


def run(commands: list[Command], state: MatchState | None = None) -> MatchState:
    """Return the state after ``commands``, decided and folded one by one.

    :param commands: The commands to run, in order.
    :param state: Where to start; a match that does not exist yet by default.
    """
    for command in commands:
        state = DECIDER.fold(DECIDER.decide(state, command), state)
    if state is None:
        msg = "run() needs at least one command when it starts from no match"
        raise ValueError(msg)
    return state


def new_match(settings: MatchSettings = FIVE_POINTS) -> MatchState:
    """Return a match that has just been created: no game has started yet."""
    create = CreateMatch(settings=settings, white=SeatId("alice"), black=SeatId("bob"))
    return run([create])


def awaiting_play(settings: MatchSettings = FIVE_POINTS) -> MatchState:
    """Return the first game after White's opening roll of 6-1, awaiting its play."""
    return run([StartGame(opening=OPENING)], new_match(settings))


def turn_start(settings: MatchSettings = FIVE_POINTS) -> MatchState:
    """Return Black's first turn: White has played its opening, the cube is centred."""
    return run([SubmitPlay(side=WHITE, play_id=PlayId(0))], awaiting_play(settings))


def cube_offered(settings: MatchSettings = FIVE_POINTS) -> MatchState:
    """Return the match after Black doubles on its first turn; White must answer."""
    return run([OfferDouble(side=BLACK)], turn_start(settings))


def resign_offered(
    level: WinLevel = WinLevel.SINGLE,
    *,
    after_rolling: bool = False,
    settings: MatchSettings = FIVE_POINTS,
) -> MatchState:
    """Return the match after Black offers to resign on its first turn.

    :param level: The level Black offers.
    :param after_rolling: Whether Black rolls 3-2 before it offers, so the dice stay
        on the board.
    :param settings: How the match is played.
    """
    rolled: list[Command] = [Roll(side=BLACK, dice=Dice(3, 2))] if after_rolling else []
    offer = OfferResignation(side=BLACK, level=level)
    return run([*rolled, offer], turn_start(settings))


def game_over() -> MatchState:
    """Return a 5-point match between its first and second games, with a game."""
    return run([AcceptResignation(side=WHITE)], resign_offered())


def match_over() -> MatchState:
    """Return a match that Black forfeited during its first turn."""
    return run([Forfeit(side=BLACK)], turn_start())


def board(white: Mapping[int, int], black: Mapping[int, int]) -> Board:
    """Return a standard board with checkers only where the mappings place them.

    :param white: White's checkers by slot, in White's numbering (0 is off, 25 the
        bar).
    :param black: Black's checkers by slot, in Black's numbering.
    """
    return Board(white=counts_from(white), black=counts_from(black))


def game_on(
    position: Board,
    *,
    turn: Side = WHITE,
    cube: Cube | None = None,
    dice: Dice | None = None,
) -> GameState:
    """Return a game on ``position``: ``turn`` to act, the cube centred by default."""
    return GameState(board=position, turn=turn, cube=cube or Cube(), dice=dice)


def hand_built(
    phase: Phase,
    game: GameState,
    *,
    settings: MatchSettings = FIVE_POINTS,
    resignation: WinLevel | None = None,
) -> MatchState:
    """Return the first game of a match in ``phase``, built by hand.

    :param phase: The phase of the match.
    :param game: The game in progress.
    :param settings: How the match is played.
    :param resignation: The level offered, in ``RESIGN_OFFERED``.
    """
    return MatchState(
        settings=settings,
        phase=phase,
        game=game,
        game_number=1,
        resignation=resignation,
    )


def turn_start_with(
    cube: Cube | None = None, *, settings: MatchSettings = FIVE_POINTS
) -> MatchState:
    """Return White's turn on the starting board, with ``cube``."""
    return hand_built(
        Phase.TURN_START, game_on(starting_board(), cube=cube), settings=settings
    )


LAST_CHECKER = board({0: 14, 1: 1}, {13: 5, 8: 5, 6: 5})
"""White has one checker left, on its 1-point; Black is far behind."""


def single_play() -> MatchState:
    """Return White awaiting its play with 6-5 and a single legal play: 1/off."""
    return hand_built(Phase.AWAITING_PLAY, game_on(LAST_CHECKER, dice=Dice(6, 5)))


class SeededDice:
    """A dice source for the tests: seeded, and counting the rolls it draws."""

    def __init__(self, seed: int = 0) -> None:
        """Seed the source; the same seed draws the same dice."""
        self._rng = random.Random(seed)  # noqa: S311 - reproducible dice, not a secret
        self.rolls = 0

    def roll(self) -> Dice:
        """Draw two dice."""
        self.rolls += 1
        return Dice(self._rng.choice(DIE_FACES), self._rng.choice(DIE_FACES))


MOST_DECISIONS = 5_000
"""A bound no game between policies comes near: a driver stops there, and fails."""


def play_match(
    white: Policy,
    black: Policy,
    *,
    dice: SeededDice,
    settings: MatchSettings = ONE_POINT,
) -> MatchState:
    """Play a match between two policies in-process, through the match decider.

    It is the loop every driver of policies runs (the arena's, the tests'): build
    the request the match awaits, let the side's policy decide, turn the decision into
    a command, and run it. When no seat owes a decision, the next game starts with
    an opening roll.

    :param white: The policy that plays White.
    :param black: The policy that plays Black.
    :param dice: The dice of every roll, openings included.
    :param settings: How the match is played: a match, never a money session, which
        would not end.
    :return: The match once it is over.
    :raises AssertionError: If it takes more than :data:`MOST_DECISIONS` decisions.
    """
    state = new_match(settings)
    for _ in range(MOST_DECISIONS):
        if state.phase is Phase.MATCH_OVER:
            return state
        request = pending_decision(state)
        if request is None:
            state = run([StartGame(opening=dice.roll())], state)
            continue
        policy = white if request.side is WHITE else black
        decision = policy_decision(policy, request)
        state = run([to_command(request, decision, roll=dice.roll)], state)
    msg = f"the match did not end within {MOST_DECISIONS} decisions"
    raise AssertionError(msg)
