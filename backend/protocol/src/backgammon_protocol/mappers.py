"""Mappers from engine values to wire values (spec BG-19, C009).

The server never builds a wire value by hand: ``api/`` passes the engine's values here
(ADR-002), and these pure functions return the protocol's models. The engine's enums
map through explicit tables (:data:`SIDES`, :data:`PHASES`, :data:`WIN_LEVELS`,
:data:`CRAWFORD_STATUSES`), so a value renamed in the engine fails a test instead of
silently changing the wire (Q011).

The engine is imported as a module, ``engine``, so that its names (``Side``,
``Phase``) never mix with the wire's ``Literal`` types of the same names.

>>> import backgammon_engine as engine
>>> settings = engine.MatchSettings(length=5, crawford=True, jacoby=False)
>>> decider = engine.MatchDecider()
>>> created = decider.fold(
...     decider.decide(
...         None,
...         engine.CreateMatch(
...             settings=settings,
...             white=engine.SeatId("alice"),
...             black=engine.SeatId("bob"),
...         ),
...     )
... )
>>> opened = decider.fold(
...     decider.decide(created, engine.StartGame(opening=engine.Dice(6, 1))), created
... )
>>> view = match_view(opened)
>>> view.phase, view.game.turn, view.game.dice, view.game.position_id
('awaiting_play', 'white', (6, 1), '4HPwATDgc/ABMA')
"""

from collections.abc import Mapping
from datetime import datetime
from types import MappingProxyType
from typing import Final

import backgammon_engine as engine
from backgammon_protocol.analysis import PositionAnalysis
from backgammon_protocol.bot import BotDecision
from backgammon_protocol.commentary import CommentaryView
from backgammon_protocol.errors import NoDecisionError
from backgammon_protocol.events import (
    CubeDroppedEvent,
    CubeOfferedEvent,
    CubeTakenEvent,
    DiceRolledEvent,
    GameStartedEvent,
    GameWonEvent,
    MatchCreatedEvent,
    MatchEvent,
    MatchForfeitedEvent,
    MatchWonEvent,
    OpeningRolledEvent,
    PlayMadeEvent,
    ResignAcceptedEvent,
    ResignOfferedEvent,
    ResignRejectedEvent,
    TurnPassedEvent,
)
from backgammon_protocol.graph import (
    CheckerMoveView,
    GraphEdgeView,
    GraphNodeView,
    PlayGraphView,
    PlayView,
)
from backgammon_protocol.history import ReplayFrame
from backgammon_protocol.messages import DecisionRequiredMessage, EventMessage
from backgammon_protocol.snapshot import (
    CheckerCounts,
    CubeView,
    GameView,
    MatchSnapshot,
    MatchView,
    ScoreView,
    SeatsView,
    SettingsView,
)
from backgammon_protocol.vocabulary import (
    COMMAND_TYPES,
    CommandType,
    CrawfordStatus,
    DecisionKind,
    ErrorCode,
    Phase,
    Side,
    WinLevel,
)

__all__ = [
    "ACTIONS",
    "CRAWFORD_STATUSES",
    "PHASES",
    "SIDES",
    "WIN_LEVELS",
    "bot_decision",
    "checker_move_view",
    "decision_message",
    "error_code",
    "event_message",
    "game_view",
    "match_event",
    "match_snapshot",
    "match_view",
    "play_graph_view",
    "replay_frame",
    "settings_view",
]

SIDES: Final[Mapping[engine.Side, Side]] = MappingProxyType(
    {engine.Side.WHITE: "white", engine.Side.BLACK: "black"}
)
"""The wire's name of each side."""

PHASES: Final[Mapping[engine.Phase, Phase]] = MappingProxyType(
    {
        engine.Phase.TURN_START: "turn_start",
        engine.Phase.AWAITING_PLAY: "awaiting_play",
        engine.Phase.CUBE_OFFERED: "cube_offered",
        engine.Phase.RESIGN_OFFERED: "resign_offered",
        engine.Phase.GAME_OVER: "game_over",
        engine.Phase.MATCH_OVER: "match_over",
    }
)
"""The wire's name of each phase."""

WIN_LEVELS: Final[Mapping[engine.WinLevel, WinLevel]] = MappingProxyType(
    {
        engine.WinLevel.SINGLE: "single",
        engine.WinLevel.GAMMON: "gammon",
        engine.WinLevel.BACKGAMMON: "backgammon",
    }
)
"""The wire's name of each level of win, or of resignation."""

CRAWFORD_STATUSES: Final[Mapping[engine.CrawfordStatus, CrawfordStatus]] = (
    MappingProxyType(
        {
            engine.CrawfordStatus.NONE: "none",
            engine.CrawfordStatus.CRAWFORD: "crawford",
            engine.CrawfordStatus.POST_CRAWFORD: "post_crawford",
        }
    )
)
"""The wire's name of each Crawford status."""


# --------------------------------------------------------------------- the match


def settings_view(settings: engine.MatchSettings) -> SettingsView:
    """Return how a match is played, as the wire writes it.

    :param settings: The match's settings.
    :return: The settings, with the variant named.
    """
    return SettingsView(
        length=settings.length,
        crawford=settings.crawford,
        jacoby=settings.jacoby,
        max_cube=settings.max_cube,
        variant=settings.variant.name,
    )


def game_view(game: engine.GameState) -> GameView:
    """Return a game as the wire writes it, with its board's Position ID.

    :param game: The game.
    :return: The game; its ``position_id`` is GNU Backgammon's Position ID of the board
        with the side on turn on roll.
    :raises InvalidPositionIdError: If the variant has more than 15 checkers a side,
        which a Position ID cannot hold; no registered variant has.
    """
    owner = game.cube.owner
    return GameView(
        board=CheckerCounts(white=game.board.white, black=game.board.black),
        turn=SIDES[game.turn],
        cube=CubeView(
            value=game.cube.value, owner=None if owner is None else SIDES[owner]
        ),
        dice=None if game.dice is None else (game.dice.first, game.dice.second),
        position_id=engine.encode_position_id(game.board, game.turn),
    )


def match_view(state: engine.MatchState) -> MatchView:
    """Return a match as the wire writes it: the view a client shows as it is.

    :param state: The match.
    :return: The view, field for field the engine's state.
    """
    return MatchView(
        settings=settings_view(state.settings),
        phase=PHASES[state.phase],
        score=ScoreView(white=state.score.white, black=state.score.black),
        game_number=state.game_number,
        crawford=CRAWFORD_STATUSES[state.crawford],
        game=None if state.game is None else game_view(state.game),
        resignation=None
        if state.resignation is None
        else WIN_LEVELS[state.resignation],
        winner=None if state.winner is None else SIDES[state.winner],
    )


def match_snapshot(
    match_id: str, seq: int, seats: SeatsView, state: engine.MatchState
) -> MatchSnapshot:
    """Return the snapshot of a match: its view, with what the server knows of it.

    :param match_id: The match's id, chosen by the server.
    :param seq: The ``seq`` of the last event folded into ``state``.
    :param seats: Who sits on each side; the engine's state keeps no seats.
    :param state: The match after that event.
    :return: The snapshot.
    """
    return MatchSnapshot(
        match_id=match_id, seq=seq, seats=seats, state=match_view(state)
    )


# --------------------------------------------------------------------- the graph


def checker_move_view(move: engine.CheckerMove) -> CheckerMoveView:
    """Return a checker move as the wire writes it: ``from``, ``to``, ``die``, ``hit``.

    :param move: The move, in the mover's own pip numbers.
    :return: The move.
    """
    return CheckerMoveView.model_validate(
        {"from": move.from_point, "to": move.to_point, "die": move.die, "hit": move.hit}
    )


def play_graph_view(graph: engine.PlayGraph) -> PlayGraphView:
    """Return a legal-move graph as the wire writes it, node for node and play for play.

    :param graph: The graph of a roll, as :func:`~backgammon_engine.play_graph` builds
        it.
    :return: The graph, in the shape of ``contracts/fixtures/play-graphs.json``.
    """
    return PlayGraphView(
        nodes=tuple(_node_view(node) for node in graph.nodes),
        plays=tuple(
            PlayView(
                id=index, moves=tuple(checker_move_view(move) for move in play.moves)
            )
            for index, play in enumerate(graph.plays)
        ),
    )


def _node_view(node: engine.GraphNode) -> GraphNodeView:
    """Return a node with its edges."""
    return GraphNodeView(
        id=node.id,
        dice_left=node.dice_left,
        play_id=node.play_id,
        edges=tuple(_edge_view(edge) for edge in node.edges),
    )


def _edge_view(edge: engine.GraphEdge) -> GraphEdgeView:
    """Return an edge: its move and the node it leads to."""
    move = edge.move
    return GraphEdgeView.model_validate(
        {
            "from": move.from_point,
            "to": move.to_point,
            "die": move.die,
            "hit": move.hit,
            "target": edge.target,
        }
    )


# --------------------------------------------------------------------- events

type _SideOnlyEvent = (
    engine.TurnPassed
    | engine.CubeOffered
    | engine.CubeTaken
    | engine.CubeDropped
    | engine.ResignAccepted
    | engine.ResignRejected
    | engine.MatchForfeited
)
"""The engine events whose only fact is a side."""


def match_event(event: engine.Event) -> MatchEvent:
    """Return an engine event as the wire writes it: its ``type`` and its facts.

    :param event: An event of the match's log.
    :return: The event's DTO, whose ``type`` is the event's name in snake case.

    >>> import backgammon_engine as engine
    >>> match_event(engine.DiceRolled(side=engine.Side.BLACK, dice=engine.Dice(5, 2)))
    DiceRolledEvent(type='dice_rolled', side='black', dice=(5, 2))
    """
    mapped: MatchEvent
    match event:
        case engine.MatchCreated():
            mapped = MatchCreatedEvent(
                type="match_created",
                settings=settings_view(event.settings),
                white=event.white,
                black=event.black,
            )
        case engine.GameStarted():
            mapped = GameStartedEvent(
                type="game_started",
                number=event.number,
                score=ScoreView(white=event.score.white, black=event.score.black),
                crawford=CRAWFORD_STATUSES[event.crawford],
            )
        case engine.OpeningRolled():
            opener = event.opener
            mapped = OpeningRolledEvent(
                type="opening_rolled",
                dice=(event.dice.first, event.dice.second),
                opener=None if opener is None else SIDES[opener],
            )
        case engine.DiceRolled():
            mapped = DiceRolledEvent(
                type="dice_rolled",
                side=SIDES[event.side],
                dice=(event.dice.first, event.dice.second),
            )
        case engine.PlayMade():
            mapped = PlayMadeEvent(
                type="play_made",
                side=SIDES[event.side],
                moves=tuple(checker_move_view(move) for move in event.play.moves),
            )
        case engine.ResignOffered():
            mapped = ResignOfferedEvent(
                type="resign_offered",
                side=SIDES[event.side],
                level=WIN_LEVELS[event.level],
            )
        case engine.GameWon():
            mapped = GameWonEvent(
                type="game_won",
                winner=SIDES[event.winner],
                level=WIN_LEVELS[event.level],
                points=event.points,
            )
        case engine.MatchWon():
            mapped = MatchWonEvent(type="match_won", winner=SIDES[event.winner])
        case _:
            mapped = _side_only_event(event)
    return mapped


def _side_only_event(event: _SideOnlyEvent) -> MatchEvent:
    """Return an event whose only fact is a side."""
    side = SIDES[event.side]
    mapped: MatchEvent
    match event:
        case engine.TurnPassed():
            mapped = TurnPassedEvent(type="turn_passed", side=side)
        case engine.CubeOffered():
            mapped = CubeOfferedEvent(type="cube_offered", side=side)
        case engine.CubeTaken():
            mapped = CubeTakenEvent(type="cube_taken", side=side)
        case engine.CubeDropped():
            mapped = CubeDroppedEvent(type="cube_dropped", side=side)
        case engine.ResignAccepted():
            mapped = ResignAcceptedEvent(type="resign_accepted", side=side)
        case engine.ResignRejected():
            mapped = ResignRejectedEvent(type="resign_rejected", side=side)
        case _:
            mapped = MatchForfeitedEvent(type="match_forfeited", side=side)
    return mapped


def event_message(
    seq: int,
    event: engine.Event,
    state: engine.MatchState,
    commentary: tuple[CommentaryView, ...] = (),
) -> EventMessage:
    """Return the ``event`` message of one event of the match's log.

    :param seq: The event's position in the log, from 1.
    :param event: The event.
    :param state: The match after the event: the fold of the log up to ``seq``.
    :param commentary: What the bot that caused the event said with it, if anything
        (BG-66).
    :return: The message, with the event and the view of ``state`` (Q006).
    """
    return EventMessage(
        type="event",
        seq=seq,
        event=match_event(event),
        state=match_view(state),
        commentary=commentary,
    )


def replay_frame(
    seq: int,
    event: engine.Event,
    state: engine.MatchState,
    analysis: PositionAnalysis | None = None,
    commentary: tuple[CommentaryView, ...] = (),
) -> ReplayFrame:
    """Return the frame of one event of the match's log, for a replay.

    The same event and view as :func:`event_message`, without the message's ``type``.

    :param seq: The event's position in the log, from 1.
    :param event: The event.
    :param state: The match after the event: the fold of the log up to ``seq``.
    :param analysis: The network's analysis of the position the frame shows, if the
        server has one (BG-64).
    :param commentary: What the bot that caused the event said with it, if anything
        (BG-66).
    :return: The frame.
    """
    return ReplayFrame(
        seq=seq,
        event=match_event(event),
        state=match_view(state),
        analysis=analysis,
        commentary=commentary,
    )


# --------------------------------------------------------------------- decisions

ACTIONS: Final[Mapping[type[engine.Command], CommandType]] = MappingProxyType(
    {
        engine.Roll: "roll",
        engine.SubmitPlay: "submit_play",
        engine.OfferDouble: "offer_double",
        engine.TakeDouble: "respond_double",
        engine.DropDouble: "respond_double",
        engine.OfferResignation: "offer_resign",
        engine.AcceptResignation: "respond_resign",
        engine.RejectResignation: "respond_resign",
        engine.StartGame: "ready",
    }
)
"""The wire's command type of each engine command a seat sends. ``CreateMatch`` (a
REST request) and ``Forfeit`` (sent by the server) have none."""

_DECISION_KINDS: Final[Mapping[engine.Phase, DecisionKind]] = MappingProxyType(
    {
        engine.Phase.TURN_START: "turn",
        engine.Phase.AWAITING_PLAY: "play",
        engine.Phase.CUBE_OFFERED: "double",
        engine.Phase.RESIGN_OFFERED: "resignation",
        engine.Phase.GAME_OVER: "next_game",
    }
)
"""The decision each phase waits for; ``MATCH_OVER`` waits for none."""

_DECIDER: Final = engine.MatchDecider()
"""The engine's decider, asked which commands a side may send: it holds no state."""

_ANY_DICE: Final = engine.Dice(2, 1)
"""Dice for the commands that carry some: the decider checks who may roll or start a
game, not what the dice show."""


def decision_message(
    state: engine.MatchState,
    side: engine.Side,
    *,
    turn_id: int,
    deadline: datetime | None = None,
) -> DecisionRequiredMessage:
    """Return the decision ``side`` must make in ``state``, as ``decision_required``.

    The kind comes from the phase; the actions are the commands the engine's decider
    accepts from ``side`` now, so the cube's rules (the Crawford game, the cube's
    owner, the maximum) are the engine's alone (spec BG-19, L001); a play decision
    carries the legal-move graph of the roll.

    :param state: The match.
    :param side: The side that must act; in hot-seat, the client holds both.
    :param turn_id: The decision's id, chosen by the server.
    :param deadline: When the decision times out, with its time zone; ``None`` if it
        does not.
    :return: The message.
    :raises NoDecisionError: If the match is over, or ``side`` may send no command.

    >>> import backgammon_engine as engine
    >>> settings = engine.MatchSettings(length=5, crawford=True, jacoby=False)
    >>> new = engine.MatchState(settings=settings, phase=engine.Phase.GAME_OVER)
    >>> decision = decision_message(new, engine.Side.WHITE, turn_id=1)
    >>> decision.kind, decision.actions
    ('next_game', ('ready',))
    """
    kind, actions = _kind_and_actions(state, side)
    return DecisionRequiredMessage(
        type="decision_required",
        turn_id=turn_id,
        side=SIDES[side],
        kind=kind,
        actions=actions,
        graph=_roll_graph(state, side),
        deadline=deadline,
    )


def bot_decision(
    match_id: str,
    state: engine.MatchState,
    side: engine.Side,
    *,
    turn_id: int,
    deadline: datetime | None = None,
) -> BotDecision:
    """Return the decision ``side`` must make in ``state``, as the Bot API sends it.

    The kind and the actions are those of :func:`decision_message`; the decision
    carries the match view instead of a browser's event stream, and for a play the
    legal plays as a numbered list, without the graph: a bot names its play by its id
    (ADR-003).

    :param match_id: The match's id, chosen by the server.
    :param state: The match.
    :param side: The side the bot plays, which must act.
    :param turn_id: The decision's id, chosen by the server.
    :param deadline: When the decision times out, with its time zone; ``None`` if it
        does not.
    :return: The decision.
    :raises NoDecisionError: If the match is over, or ``side`` may send no command.

    >>> import backgammon_engine as engine
    >>> settings = engine.MatchSettings(length=5, crawford=True, jacoby=False)
    >>> new = engine.MatchState(settings=settings, phase=engine.Phase.GAME_OVER)
    >>> decision = bot_decision("m-1", new, engine.Side.BLACK, turn_id=1)
    >>> decision.match_id, decision.kind, decision.actions, decision.plays
    ('m-1', 'next_game', ('ready',), None)
    """
    kind, actions = _kind_and_actions(state, side)
    return BotDecision(
        type="decision",
        match_id=match_id,
        turn_id=turn_id,
        side=SIDES[side],
        kind=kind,
        actions=actions,
        state=match_view(state),
        plays=_roll_plays(state, side),
        deadline=deadline,
    )


def _kind_and_actions(
    state: engine.MatchState, side: engine.Side
) -> tuple[DecisionKind, tuple[CommandType, ...]]:
    """Return what ``side`` must decide in ``state``, and the commands it may send.

    :raises NoDecisionError: If the match is over, or ``side`` may send no command.
    """
    kind = _DECISION_KINDS.get(state.phase)
    if kind is None:
        msg = "the match is over: no side has a decision to make"
        raise NoDecisionError(msg)
    accepted = {
        ACTIONS[command]
        for command in engine.accepted_commands(state.phase)
        if command in ACTIONS and _accepts(state, _plausible(command, side))
    }
    if not accepted:
        msg = (
            f"{side.name.title()} has nothing to decide in {state.phase.name}: the "
            "match accepts no command from it now"
        )
        raise NoDecisionError(msg)
    return kind, tuple(action for action in COMMAND_TYPES if action in accepted)


def _roll_plays(
    state: engine.MatchState, side: engine.Side
) -> tuple[PlayView, ...] | None:
    """Return the legal plays of the roll ``side`` must play, if a play is awaited.

    They are the engine's ``legal_plays``, in the order that numbers them: the plays of
    the turn's graph, without the graph.
    """
    plays: tuple[PlayView, ...] | None
    match state:
        case engine.MatchState(
            phase=engine.Phase.AWAITING_PLAY,
            game=engine.GameState(board=board, dice=engine.Dice() as dice),
        ):
            plays = tuple(
                PlayView(
                    id=index,
                    moves=tuple(checker_move_view(move) for move in play.moves),
                )
                for index, play in enumerate(engine.legal_plays(board, side, dice))
            )
        case _:
            plays = None
    return plays


def _roll_graph(state: engine.MatchState, side: engine.Side) -> PlayGraphView | None:
    """Return the graph of the roll ``side`` must play, if a play is awaited."""
    graph: PlayGraphView | None
    match state:
        case engine.MatchState(
            phase=engine.Phase.AWAITING_PLAY,
            game=engine.GameState(board=board, dice=engine.Dice() as dice),
        ):
            graph = play_graph_view(engine.play_graph(board, side, dice))
        case _:
            graph = None
    return graph


def _plausible(kind: type[engine.Command], side: engine.Side) -> engine.Command:
    """Return a command of ``kind`` from ``side``, to ask the decider about it."""
    commands: dict[type[engine.Command], engine.Command] = {
        engine.Roll: engine.Roll(side=side, dice=_ANY_DICE),
        engine.SubmitPlay: engine.SubmitPlay(side=side, play_id=engine.PlayId(0)),
        engine.OfferDouble: engine.OfferDouble(side=side),
        engine.TakeDouble: engine.TakeDouble(side=side),
        engine.DropDouble: engine.DropDouble(side=side),
        engine.OfferResignation: engine.OfferResignation(
            side=side, level=engine.WinLevel.SINGLE
        ),
        engine.AcceptResignation: engine.AcceptResignation(side=side),
        engine.RejectResignation: engine.RejectResignation(side=side),
        engine.StartGame: engine.StartGame(opening=_ANY_DICE),
    }
    return commands[kind]


def _accepts(state: engine.MatchState, command: engine.Command) -> bool:
    """Tell whether the decider accepts ``command`` in ``state``."""
    try:
        _DECIDER.decide(state, command)
    except engine.IllegalCommandError:
        return False
    return True


# --------------------------------------------------------------------- errors

_ERROR_CODES: Final[tuple[tuple[type[engine.EngineError], ErrorCode], ...]] = (
    (engine.WrongPhaseError, "WRONG_PHASE"),
    (engine.WrongSideError, "WRONG_SIDE"),
    (engine.UnknownPlayError, "UNKNOWN_PLAY"),
    (engine.CubeUnavailableError, "CUBE_UNAVAILABLE"),
)
"""The engine's refusals of a command and their codes; a subclass has its base's."""


def error_code(error: engine.EngineError) -> ErrorCode:
    """Return the code of an engine error, as an ``error`` message carries it.

    The engine's refusals of a command have their own codes; any other engine error is
    a failure the client cannot fix, ``INTERNAL_ERROR``. The application's own errors
    (a stale turn, a missing seat) are mapped by ``api/``, which knows them.

    :param error: The error the engine raised.
    :return: Its code.

    >>> import backgammon_engine as engine
    >>> error_code(engine.CrawfordCubeError("nobody may double in the Crawford game"))
    'CUBE_UNAVAILABLE'
    """
    for kind, code in _ERROR_CODES:
        if isinstance(error, kind):
            return code
    return "INTERNAL_ERROR"
