"""Helpers that build matches and drive them through the decider, for the match tests.

The tests import this module as ``match_builders``: the root ``pyproject.toml`` puts
the engine's tests folder on pytest's ``pythonpath``. Most states are reached the way
the server reaches them, by running commands through the decider from no match at
all; :func:`game_on` builds a state by hand for positions that an opening roll cannot
reach quickly.
"""

from collections.abc import Iterator
from dataclasses import replace

from builders import notation, position

from backgammon_engine.board import Board
from backgammon_engine.codecs import (
    decode_match_id,
    encode_match_id,
    encode_position_id,
)
from backgammon_engine.cube import Cube
from backgammon_engine.dice import Dice, DieFace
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
    SeatId,
    StartGame,
    SubmitPlay,
    TakeDouble,
)
from backgammon_engine.match.decider import MatchDecider
from backgammon_engine.match.events import Event
from backgammon_engine.match.transitions import TRANSITIONS, Transition
from backgammon_engine.movegen.fast import legal_plays
from backgammon_engine.movegen.graph import PlayId
from backgammon_engine.points import counts_from
from backgammon_engine.side import Side
from backgammon_engine.state import (
    GameState,
    MatchSettings,
    MatchState,
    Phase,
    Score,
    WinLevel,
)
from backgammon_engine.variants import Variant, VariantName

DECIDER = MatchDecider()
"""The decider every match test uses: it holds no state, so one serves all."""

ALICE = SeatId("alice")
BOB = SeatId("bob")
WHITE = Side.WHITE
BLACK = Side.BLACK

FIVE_POINTS = MatchSettings(length=5, crawford=True, jacoby=False)
THREE_POINTS = MatchSettings(length=3, crawford=True, jacoby=False)
ONE_POINT = MatchSettings(length=1, crawford=True, jacoby=False)
NO_CRAWFORD = MatchSettings(length=5, crawford=False, jacoby=False)
MONEY = MatchSettings(length=None, crawford=False, jacoby=False)
JACOBY = MatchSettings(length=None, crawford=False, jacoby=True)

SPRINT = Variant(
    name=VariantName("sprint"), start_layout=counts_from({2: 2}), checkers_per_side=2
)
"""Two checkers a side on the 2-point: most games last one or two rolls."""

RUNNERS = Variant(
    name=VariantName("runners"),
    start_layout=counts_from({6: 1, 1: 1}),
    checkers_per_side=2,
)
"""One checker a side on the 6-point and one on the ace point."""

CLOSED = Variant(
    name=VariantName("closed"),
    start_layout=counts_from({25: 2, 1: 2, 2: 2, 3: 2, 4: 2, 5: 2, 6: 2}),
    checkers_per_side=14,
)
"""Two checkers a side on the bar, facing a closed home board: nobody can ever move."""


DANCE = position({25: 1, 6: 14}, {19: 2, 20: 2, 21: 2, 22: 2, 23: 2, 24: 2})
"""White on the bar, facing Black's closed home board: no roll lets it enter."""

LAST_CHECKER = position({3: 1}, {19: 14})
"""White's last checker on its 3-point, which 2-1 bears off; Black has one off."""


def create(settings: MatchSettings = FIVE_POINTS) -> MatchState:
    """Return a new match between Alice (White) and Bob (Black), before any game.

    :param settings: How the match is played.
    """
    return run(None, CreateMatch(settings=settings, white=ALICE, black=BOB))


def run(state: MatchState | None, *commands: Command) -> MatchState:
    """Run commands through the decider, one after the other, and return the state.

    :param state: The state to start from; ``None`` before the match exists.
    :param commands: The commands; each must be accepted.
    """
    state, _ = play_out(state, *commands)
    return state


def play_out(
    state: MatchState | None, *commands: Command
) -> tuple[MatchState, list[Event]]:
    """Run commands through the decider, and return the state and the events.

    :param state: The state to start from; ``None`` before the match exists.
    :param commands: The commands; each must be accepted.
    :return: The final state, and every event the commands caused, in order.
    """
    events: list[Event] = []
    for command in commands:
        caused = DECIDER.decide(state, command)
        events += caused
        state = DECIDER.fold(caused, state)
    assert state is not None, "no command was run"
    return state, events


def submit(state: MatchState, written: str) -> SubmitPlay:
    """Return the command that plays the legal play written ``written``.

    :param state: A match awaiting a play.
    :param written: The play in the notation of :func:`builders.notation`, such as
        ``"13/7 8/7"``, in canonical order.
    :raises AssertionError: If no legal play is written that way; the message lists
        the legal plays.
    """
    assert state.game is not None
    assert state.game.dice is not None
    side = state.game.turn
    plays = legal_plays(state.game.board, side, state.game.dice)
    written_plays = [notation(play.moves) for play in plays]
    assert written in written_plays, f"{written!r} is not one of {written_plays}"
    return SubmitPlay(side=side, play_id=PlayId(written_plays.index(written)))


def game_on(
    board: Board,
    *,
    turn: Side = WHITE,
    dice: Dice | None = None,
    settings: MatchSettings = FIVE_POINTS,
) -> MatchState:
    """Build a match whose first game is in progress on ``board``, by hand.

    The match awaits a play if there are dice, and the start of a turn otherwise; the
    score is 0-0 and the cube centred. Change the rest with :func:`with_cube` or
    :func:`dataclasses.replace`.

    :param board: The position; it must belong to the settings' variant.
    :param turn: The side on turn.
    :param dice: The dice to play, if they are rolled.
    :param settings: How the match is played.
    """
    return MatchState(
        settings=settings,
        phase=Phase.TURN_START if dice is None else Phase.AWAITING_PLAY,
        game=GameState(board=board, turn=turn, dice=dice),
        game_number=1,
    )


def with_cube(state: MatchState, cube: Cube) -> MatchState:
    """Return ``state`` with its game's cube replaced.

    :param state: A match with a game.
    :param cube: The new cube.
    """
    assert state.game is not None
    return replace(state, game=replace(state.game, cube=cube))


def position_id_of(state: MatchState) -> str | None:
    """Return the Position ID that goes with ``state``'s Match ID, if it has a game.

    It is the game's board with the side on turn on roll (spec BG-11, M004).

    :param state: The match.
    """
    if state.game is None:
        return None
    return encode_position_id(state.game.board, state.game.turn)


def through_the_ids(state: MatchState) -> MatchState:
    """Return ``state`` encoded as GNU Backgammon IDs and decoded back.

    The decoding gets the state's own settings and game number, which the IDs do not
    hold.

    :param state: The match.
    """
    return decode_match_id(
        encode_match_id(state),
        position_id_of(state),
        settings=state.settings,
        game_number=state.game_number,
    )


class ScriptedDice:
    """A dice source for tests: it hands out the rolls it was given, in order.

    The server draws dice from an unpredictable source and the arena from a seeded
    one; either way the dice reach the decider inside commands, as here.

    :param rolls: The rolls, each as its two faces.
    """

    def __init__(self, *rolls: tuple[DieFace, DieFace]) -> None:
        """Keep the rolls to hand out."""
        self._rolls: Iterator[Dice] = iter([Dice(*roll) for roll in rolls])

    def roll(self) -> Dice:
        """Return the next roll."""
        return next(self._rolls)

    def left(self) -> int:
        """Return how many rolls have not been handed out; this uses them up."""
        return sum(1 for _ in self._rolls)


# --------------------------------------------------------------------- tables


def row_of(
    before: MatchState | None,
    command: Command,
    events: tuple[Event, ...],
    after: MatchState,
) -> Transition:
    """Return the one row of the transition table that a decision followed.

    :param before: The state the command was decided in.
    :param command: The command.
    :param events: The events that ``decide`` returned.
    :param after: The state the events folded into.
    :raises AssertionError: If no row, or more than one, matches.
    """
    phase = None if before is None else before.phase
    kinds = tuple(type(event) for event in events)
    rows = [
        row
        for row in TRANSITIONS
        if row.phase is phase
        and row.command is type(command)
        and row.events == kinds
        and row.next_phase is after.phase
    ]
    assert len(rows) == 1, (phase, type(command).__name__, kinds, after.phase, rows)
    return rows[0]


def opened() -> MatchState:
    """A match whose first game has just started: White plays 3-1."""
    return run(create(), StartGame(opening=Dice(3, 1)))


def black_to_roll() -> MatchState:
    """The first game after White's opening play: Black is on turn, before rolling."""
    state = opened()
    return run(state, submit(state, "8/5 6/5"))


def phase_states() -> dict[str, MatchState | None]:
    """Return one real state per phase, reached by commands from no match.

    Two states are pending resignations: one offered before rolling, one after.
    """
    return {
        "no match": None,
        "GAME_OVER": create(),
        "TURN_START": black_to_roll(),
        "AWAITING_PLAY": opened(),
        "CUBE_OFFERED": run(black_to_roll(), OfferDouble(side=BLACK)),
        "RESIGN_OFFERED before rolling": run(
            black_to_roll(), OfferResignation(side=BLACK, level=WinLevel.SINGLE)
        ),
        "RESIGN_OFFERED after rolling": run(
            opened(), OfferResignation(side=WHITE, level=WinLevel.GAMMON)
        ),
        "MATCH_OVER": run(create(), Forfeit(side=WHITE)),
    }


def plausible(kind: type[Command], state: MatchState | None) -> Command:
    """Return a command of ``kind`` from the side that would send it in ``state``.

    The side on turn rolls, plays, doubles, resigns and forfeits; its opponent
    answers offers. Where no game is in progress, White sends them.

    :param kind: The kind of command.
    :param state: The state it is sent in.
    """
    actor = WHITE if state is None or state.game is None else state.game.turn
    answerer = actor.opponent
    commands: dict[type[Command], Command] = {
        CreateMatch: CreateMatch(settings=FIVE_POINTS, white=ALICE, black=BOB),
        StartGame: StartGame(opening=Dice(5, 2)),
        Roll: Roll(side=actor, dice=Dice(5, 2)),
        SubmitPlay: SubmitPlay(side=actor, play_id=PlayId(0)),
        OfferDouble: OfferDouble(side=actor),
        TakeDouble: TakeDouble(side=answerer),
        DropDouble: DropDouble(side=answerer),
        OfferResignation: OfferResignation(side=actor, level=WinLevel.SINGLE),
        AcceptResignation: AcceptResignation(side=answerer),
        RejectResignation: RejectResignation(side=answerer),
        Forfeit: Forfeit(side=actor),
    }
    return commands[kind]


def row_scenarios() -> list[tuple[MatchState | None, Command]]:
    """Return one state and command per row of the transition table, in its order."""
    closed = MatchSettings(length=5, crawford=True, jacoby=False, variant=CLOSED)
    last = game_on(LAST_CHECKER, dice=Dice(2, 1))
    match_point = replace(last, score=Score(white=4))
    offered = run(black_to_roll(), OfferDouble(side=BLACK))
    black_at_match_point = replace(black_to_roll(), score=Score(black=4))
    before = run(black_to_roll(), OfferResignation(side=BLACK, level=WinLevel.SINGLE))
    after = run(opened(), OfferResignation(side=WHITE, level=WinLevel.SINGLE))
    resigned_at_match_point = run(
        replace(opened(), score=Score(black=4)),
        OfferResignation(side=WHITE, level=WinLevel.SINGLE),
    )
    return [
        (None, CreateMatch(settings=FIVE_POINTS, white=ALICE, black=BOB)),
        (create(), StartGame(opening=Dice(4, 4))),
        (create(), StartGame(opening=Dice(3, 1))),
        (create(closed), StartGame(opening=Dice(5, 2))),
        (create(), Forfeit(side=BLACK)),
        (black_to_roll(), Roll(side=BLACK, dice=Dice(6, 5))),
        (game_on(DANCE), Roll(side=WHITE, dice=Dice(6, 6))),
        (black_to_roll(), OfferDouble(side=BLACK)),
        (black_to_roll(), OfferResignation(side=BLACK, level=WinLevel.GAMMON)),
        (black_to_roll(), Forfeit(side=WHITE)),
        (opened(), SubmitPlay(side=WHITE, play_id=PlayId(0))),
        (last, submit(last, "3/1 1/off")),
        (match_point, submit(match_point, "3/1 1/off")),
        (opened(), OfferResignation(side=WHITE, level=WinLevel.BACKGAMMON)),
        (opened(), Forfeit(side=BLACK)),
        (offered, TakeDouble(side=WHITE)),
        (offered, DropDouble(side=WHITE)),
        (run(black_at_match_point, OfferDouble(side=BLACK)), DropDouble(side=WHITE)),
        (offered, Forfeit(side=WHITE)),
        (before, AcceptResignation(side=WHITE)),
        (resigned_at_match_point, AcceptResignation(side=BLACK)),
        (before, RejectResignation(side=WHITE)),
        (after, RejectResignation(side=BLACK)),
        (after, Forfeit(side=WHITE)),
    ]
