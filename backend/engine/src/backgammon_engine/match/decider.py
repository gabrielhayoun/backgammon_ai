"""The match decider: the rules of a match as two pure functions (ADR-004).

:meth:`MatchDecider.decide` checks a command against the match's phase, the side that
sends it and the rules, and returns the events it causes, or raises a domain error.
:meth:`MatchDecider.evolve` applies one event to the state; it checks nothing against
the rules, because an event is a fact. A match's state is the fold of its events, from
no match at all (``None``) or from a snapshot: :meth:`MatchDecider.fold`.

The decider reads nothing but its arguments: no clock, no random generator. Dice come
in commands, drawn by the application from its dice source, and are recorded in
events before anyone sees them, so replaying a log never rolls again.
"""

from collections.abc import Iterable
from dataclasses import replace
from typing import overload

from backgammon_engine.board import Board, starting_board
from backgammon_engine.cube import Cube
from backgammon_engine.dice import Dice
from backgammon_engine.errors import (
    CrawfordCubeError,
    CubeLimitError,
    CubeOwnerError,
    InvalidStateError,
    UnknownPlayError,
    WrongPhaseError,
    WrongSideError,
)
from backgammon_engine.match.commands import (
    AcceptResignation,
    Command,
    CreateMatch,
    DropDouble,
    OfferDouble,
    OfferResignation,
    RejectResignation,
    Roll,
    StartGame,
    SubmitPlay,
    TakeDouble,
)
from backgammon_engine.match.events import (
    CubeDropped,
    CubeOffered,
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
    ResignAccepted,
    ResignOffered,
    ResignRejected,
    TurnPassed,
)
from backgammon_engine.match.scoring import game_points, win_level
from backgammon_engine.match.transitions import accepted_commands, command_name
from backgammon_engine.movegen.fast import legal_plays
from backgammon_engine.movegen.reference import apply_play
from backgammon_engine.play import Play
from backgammon_engine.points import OFF
from backgammon_engine.side import Side
from backgammon_engine.state import (
    CrawfordStatus,
    GameState,
    MatchState,
    Phase,
    Score,
    WinLevel,
)

__all__ = ["MatchDecider"]


class MatchDecider:
    """The rules of a match: what a command causes, and what an event changes.

    The decider holds no state, so one instance serves every match. It plays complete
    matches and money sessions: the opening roll, turns that pass when no play is
    possible, plays chosen by their id among the legal plays, the doubling cube,
    resignations, scoring, the Crawford rule and forfeits.

    >>> from backgammon_engine.dice import Dice
    >>> from backgammon_engine.match.commands import CreateMatch, SeatId, StartGame
    >>> from backgammon_engine.state import MatchSettings
    >>> decider = MatchDecider()
    >>> settings = MatchSettings(length=5, crawford=True, jacoby=False)
    >>> alice, bob = SeatId("alice"), SeatId("bob")
    >>> create = CreateMatch(settings=settings, white=alice, black=bob)
    >>> new = decider.fold(decider.decide(None, create))
    >>> events = decider.decide(new, StartGame(opening=Dice(6, 1)))
    >>> [type(event).__name__ for event in events]
    ['GameStarted', 'OpeningRolled']
    >>> decider.fold(events, new).phase
    <Phase.AWAITING_PLAY: 'awaiting_play'>
    """

    __slots__ = ()

    def decide(self, state: MatchState | None, command: Command) -> tuple[Event, ...]:
        """Return the events that ``command`` causes in ``state``.

        The checks come in a fixed order: the phase must accept the command (the
        transition table), the command must come from the side that may act, and it
        must follow the rules (a legal play id, a cube that may be turned).

        :param state: The match, or ``None`` before it exists.
        :param command: What a seat, or the server, asks the match to do.
        :return: The events, in order; folding them gives the next state.
        :raises WrongPhaseError: If the phase does not accept the command.
        :raises WrongSideError: If the command comes from a side that may not act.
        :raises UnknownPlayError: If a play id names no legal play of the roll.
        :raises CubeUnavailableError: If a double is refused: in the Crawford game
            (:class:`~backgammon_engine.errors.CrawfordCubeError`), by the side that
            does not own the cube (:class:`~backgammon_engine.errors.CubeOwnerError`),
            or above the maximum (:class:`~backgammon_engine.errors.CubeLimitError`).
        """
        _check_phase(None if state is None else state.phase, command)
        if isinstance(command, CreateMatch):
            created = MatchCreated(
                settings=command.settings, white=command.white, black=command.black
            )
            return (created,)
        current = _present(state, "the transition table accepts only create_match")
        match command:
            case StartGame():
                events = _start_game(current, command)
            case Roll():
                events = _roll(current, command)
            case SubmitPlay():
                events = _submit(current, command)
            case OfferDouble():
                events = _offer_double(current, command)
            case TakeDouble():
                _answer(current, command)
                events = (CubeTaken(side=command.side),)
            case DropDouble():
                events = _drop(current, command)
            case OfferResignation():
                _turn(current, command)
                events = (ResignOffered(side=command.side, level=command.level),)
            case AcceptResignation():
                events = _accept(current, command)
            case RejectResignation():
                _answer(current, command)
                events = (ResignRejected(side=command.side),)
            case _:
                events = (MatchForfeited(side=command.side),)
        return events

    def evolve(self, state: MatchState | None, event: Event) -> MatchState:
        """Return the state after ``event``.

        An event is a fact: nothing is checked against the rules. The states built
        still check their own invariants, so a log that :meth:`decide` could not have
        produced fails loudly instead of building a wrong state.

        :param state: The match, or ``None`` before its first event.
        :param event: The event to apply.
        :return: The next state.
        :raises InvalidStateError: If the event needs a match, or a game in progress,
            that is not there.
        """
        if isinstance(event, MatchCreated):
            return MatchState(settings=event.settings, phase=Phase.GAME_OVER)
        name = type(event).__name__
        current = _present(state, f"a match's log starts with MatchCreated, not {name}")
        match event:
            case GameStarted():
                evolved = replace(
                    current,
                    phase=Phase.GAME_OVER,
                    game=None,
                    game_number=event.number,
                    crawford=event.crawford,
                )
            case OpeningRolled():
                evolved = _opened(current, event)
            case DiceRolled():
                evolved = _rolled(current, event)
            case PlayMade():
                evolved = _played(current, event)
            case TurnPassed():
                evolved = _passed(current, event)
            case GameWon():
                score = _scored(current.score, event.winner, event.points)
                evolved = replace(current, phase=Phase.GAME_OVER, score=score)
            case MatchWon():
                evolved = replace(current, phase=Phase.MATCH_OVER, winner=event.winner)
            case MatchForfeited():
                evolved = _forfeited(current, event)
            case _:
                evolved = _answered(current, event)
        return evolved

    @overload
    def fold(self, events: Iterable[Event], state: MatchState) -> MatchState: ...

    @overload
    def fold(
        self, events: Iterable[Event], state: None = None
    ) -> MatchState | None: ...

    def fold(
        self, events: Iterable[Event], state: MatchState | None = None
    ) -> MatchState | None:
        """Return the state that ``events`` lead to from ``state``.

        Fold a whole log from ``None``, or the events after a snapshot from that
        snapshot: both give the same state (ADR-004's memento).

        :param events: The events, in the order they were recorded.
        :param state: The state to start from; ``None``, the start of the match, by
            default.
        :return: The state after the last event; ``state`` itself if there is none.
        """
        for event in events:
            state = self.evolve(state, event)
        return state


# --------------------------------------------------------------------- the gate


def _check_phase(phase: Phase | None, command: Command) -> None:
    """Raise :class:`WrongPhaseError` unless the table lets ``phase`` accept it."""
    accepted = accepted_commands(phase)
    if type(command) in accepted:
        return
    name = command_name(type(command))
    if phase is None:
        msg = (
            f"{name} is not accepted before the match exists: create it first, "
            "with create_match"
        )
    elif not accepted:
        msg = f"{name} is not accepted in {phase.name}: the match is over"
    else:
        msg = (
            f"{name} is not accepted in {phase.name}, which accepts {_listed(accepted)}"
        )
    raise WrongPhaseError(msg)


def _listed(kinds: Iterable[type[Command]]) -> str:
    """Name two commands or more for a message: ``forfeit, offer_double or roll``."""
    names = sorted(command_name(kind) for kind in kinds)
    return f"{', '.join(names[:-1])} or {names[-1]}"


def _present[T](value: T | None, missing: str) -> T:
    """Return ``value``, which the phase guarantees; raise if it is missing.

    The checks of :class:`MatchState` and the transition table guarantee the
    optional fields a phase needs (a match after its creation, a game during a turn,
    a level while a resignation is pending), so in a log that :meth:`decide`
    produced, this never raises. It lets the type checker know, without a cast.
    """
    if value is None:
        msg = f"the match is not in a state the decider produces: {missing}"
        raise InvalidStateError(msg)
    return value


def _turn(
    state: MatchState, command: Roll | SubmitPlay | OfferDouble | OfferResignation
) -> GameState:
    """Return the game, once sure that ``command`` comes from the side on turn."""
    game = _present(state.game, "a turn needs a game in progress")
    if command.side is not game.turn:
        msg = (
            f"{command.side.name.title()} cannot {command_name(type(command))}: it is "
            f"{game.turn.name.title()}'s turn"
        )
        raise WrongSideError(msg)
    return game


def _answer(
    state: MatchState,
    command: TakeDouble | DropDouble | AcceptResignation | RejectResignation,
) -> GameState:
    """Return the game, once sure that ``command`` comes from the side that answers.

    The side on turn has made the offer; its opponent answers it.
    """
    game = _present(state.game, "an offer needs a game in progress")
    if command.side is game.turn:
        msg = (
            f"{command.side.name.title()} cannot {command_name(type(command))}: it "
            f"made the offer, and {game.turn.opponent.name.title()} answers"
        )
        raise WrongSideError(msg)
    return game


def _game(state: MatchState, event: Event) -> GameState:
    """Return the game in progress, which ``event`` needs."""
    name = type(event).__name__
    return _present(
        state.game, f"{name} needs a game, and there is no game in progress"
    )


# --------------------------------------------------------------------- the opening


def _start_game(state: MatchState, command: StartGame) -> tuple[Event, ...]:
    """Roll the opening: a tie starts nothing; otherwise the next game starts."""
    dice = command.opening
    if dice.first == dice.second:
        return (OpeningRolled(dice=dice, opener=None),)
    opener = Side.WHITE if dice.first > dice.second else Side.BLACK
    started = GameStarted(
        number=state.game_number + 1,
        score=state.score,
        crawford=_next_crawford(state),
    )
    board = starting_board(state.settings.variant)
    return (
        started,
        OpeningRolled(dice=dice, opener=opener),
        *_passes(board, opener, dice),
    )


def _next_crawford(state: MatchState) -> CrawfordStatus:
    """Return the Crawford status of the game about to start (spec BG-12 L004)."""
    length = state.settings.length
    if not state.settings.crawford or length is None or length == 1:
        return CrawfordStatus.NONE
    if state.crawford is not CrawfordStatus.NONE:
        return CrawfordStatus.POST_CRAWFORD
    if max(state.score.white, state.score.black) == length - 1:
        return CrawfordStatus.CRAWFORD
    return CrawfordStatus.NONE


def _opened(state: MatchState, event: OpeningRolled) -> MatchState:
    """Set up the new game on its start board, unless the opening roll tied."""
    if event.opener is None:
        return state
    board = starting_board(state.settings.variant)
    game = GameState(board=board, turn=event.opener, dice=event.dice)
    return replace(state, phase=Phase.AWAITING_PLAY, game=game)


# --------------------------------------------------------------------- turns


def _roll(state: MatchState, command: Roll) -> tuple[Event, ...]:
    """Roll for the side on turn; the turn passes if the dice allow no move."""
    game = _turn(state, command)
    rolled = DiceRolled(side=command.side, dice=command.dice)
    return (rolled, *_passes(game.board, command.side, command.dice))


def _passes(board: Board, side: Side, dice: Dice) -> tuple[Event, ...]:
    """Return ``TurnPassed`` if ``side`` cannot move with ``dice``, else nothing."""
    if legal_plays(board, side, dice) == (Play(),):
        return (TurnPassed(side=side),)
    return ()


def _submit(state: MatchState, command: SubmitPlay) -> tuple[Event, ...]:
    """Record the legal play with the command's id, and the game's end if any.

    The game ends when the play bears off the mover's last checker.
    """
    game = _turn(state, command)
    dice = _present(game.dice, "a play is awaited with dice on the board")
    plays = legal_plays(game.board, command.side, dice)
    if not 0 <= command.play_id < len(plays):
        msg = (
            f"no legal play has id {command.play_id}: the {len(plays)} legal plays of "
            f"this roll are numbered 0 to {len(plays) - 1}"
        )
        raise UnknownPlayError(msg)
    play = plays[command.play_id]
    made = PlayMade(side=command.side, play=play)
    board = apply_play(game.board, command.side, play)
    if board.counts(command.side)[OFF] < board.variant.checkers_per_side:
        return (made,)
    return (made, *_won(state, game, command.side, win_level(board, command.side)))


def _won(
    state: MatchState, game: GameState, winner: Side, level: WinLevel
) -> tuple[Event, ...]:
    """End the game at ``level``; the match too, if the winner reaches its length."""
    points = game_points(state.settings, game.cube, level)
    won = GameWon(winner=winner, level=level, points=points)
    length = state.settings.length
    if length is None or state.score.of(winner) + points < length:
        return (won,)
    return (won, MatchWon(winner=winner))


# --------------------------------------------------------------------- the cube


def _offer_double(state: MatchState, command: OfferDouble) -> tuple[Event, ...]:
    """Offer the cube at twice its value, if the side on turn may turn it."""
    cube = _turn(state, command).cube
    if state.crawford is CrawfordStatus.CRAWFORD:
        msg = "nobody may double in the Crawford game"
        raise CrawfordCubeError(msg)
    if cube.owner is not None and cube.owner is not command.side:
        owner = cube.owner.name.title()
        msg = f"{owner} owns the cube at {cube.value}, so only {owner} may double it"
        raise CubeOwnerError(msg)
    if 2 * cube.value > state.settings.max_cube:
        msg = (
            f"the cube is at {cube.value}: doubling it would pass this match's "
            f"maximum of {state.settings.max_cube}"
        )
        raise CubeLimitError(msg)
    return (CubeOffered(side=command.side),)


def _drop(state: MatchState, command: DropDouble) -> tuple[Event, ...]:
    """Concede the game to the doubler, at the cube's value before the double."""
    game = _answer(state, command)
    dropped = CubeDropped(side=command.side)
    return (dropped, *_won(state, game, game.turn, WinLevel.SINGLE))


# --------------------------------------------------------------------- resignations


def _accept(state: MatchState, command: AcceptResignation) -> tuple[Event, ...]:
    """Win the game at the level the opponent offered to resign."""
    game = _answer(state, command)
    level = _present(state.resignation, "a resignation is pending with its level")
    accepted = ResignAccepted(side=command.side)
    return (accepted, *_won(state, game, command.side, level))


# --------------------------------------------------------------------- evolving


def _rolled(state: MatchState, event: DiceRolled) -> MatchState:
    """Put the dice on the board: the side on turn must play them."""
    game = _game(state, event)
    rolled = replace(game, dice=event.dice)
    return replace(state, phase=Phase.AWAITING_PLAY, game=rolled)


def _played(state: MatchState, event: PlayMade) -> MatchState:
    """Move the checkers of the play; the opponent's turn starts."""
    game = _game(state, event)
    board = apply_play(game.board, event.side, event.play)
    turned = replace(game, board=board, turn=event.side.opponent, dice=None)
    return replace(state, phase=Phase.TURN_START, game=turned)


def _scored(score: Score, winner: Side, points: int) -> Score:
    """Return ``score`` with ``points`` more for ``winner``."""
    if winner is Side.WHITE:
        return replace(score, white=score.white + points)
    return replace(score, black=score.black + points)


def _passed(state: MatchState, event: TurnPassed) -> MatchState:
    """End the turn without a play: the opponent's turn starts."""
    game = _game(state, event)
    turned = replace(game, turn=event.side.opponent, dice=None)
    return replace(state, phase=Phase.TURN_START, game=turned)


def _forfeited(state: MatchState, event: MatchForfeited) -> MatchState:
    """End the match: the forfeiting side's opponent wins, and the score stays."""
    last = None if state.game is None else replace(state.game, dice=None)
    return replace(
        state,
        phase=Phase.MATCH_OVER,
        game=last,
        resignation=None,
        winner=event.side.opponent,
    )


def _answered(
    state: MatchState,
    event: CubeOffered
    | CubeTaken
    | CubeDropped
    | ResignOffered
    | ResignAccepted
    | ResignRejected,
) -> MatchState:
    """Apply an offer of the cube or of a resignation, or its answer."""
    match event:
        case CubeOffered():
            evolved = replace(state, phase=Phase.CUBE_OFFERED)
        case CubeTaken():
            game = _game(state, event)
            cube = Cube(value=2 * game.cube.value, owner=event.side)
            evolved = replace(
                state, phase=Phase.TURN_START, game=replace(game, cube=cube)
            )
        case CubeDropped():
            evolved = replace(state, phase=Phase.GAME_OVER)
        case ResignOffered():
            evolved = replace(
                state, phase=Phase.RESIGN_OFFERED, resignation=event.level
            )
        case ResignAccepted():
            game = _game(state, event)
            evolved = replace(
                state,
                phase=Phase.GAME_OVER,
                game=replace(game, dice=None),
                resignation=None,
            )
        case _:  # ResignRejected: play resumes where the offer was made
            game = _game(state, event)
            resumed = Phase.TURN_START if game.dice is None else Phase.AWAITING_PLAY
            evolved = replace(state, phase=resumed, resignation=None)
    return evolved
