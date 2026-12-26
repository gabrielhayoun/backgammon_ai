"""Hypothesis strategies for the protocol's properties (spec BG-19, L006, T003).

The tests import this module as ``protocol_strategies``: the root ``pyproject.toml``
puts the protocol's tests folder on pytest's ``pythonpath``, next to the engine's,
whose ``strategies`` and ``match_builders`` it builds on; its prefixed name keeps it
from shadowing them.

Two kinds of values are drawn:

- wire values drawn field by field, within each model's bounds, for the round trips:
  any value a model accepts must read back from its own JSON;
- engine values, mapped: legal-move graphs of random positions and rolls, and random
  walks through a match, whose states and events are ones the server meets.
"""

from collections.abc import Callable
from datetime import timedelta, timezone
from typing import Final, get_args
from uuid import UUID

from hypothesis import strategies as st
from match_builders import DECIDER, FIVE_POINTS, JACOBY, MONEY, ONE_POINT, THREE_POINTS
from strategies import dice_rolls, positions

from backgammon_engine import (
    DIE_FACES,
    AcceptResignation,
    Command,
    CreateMatch,
    Dice,
    DropDouble,
    Event,
    IllegalCommandError,
    MatchSettings,
    MatchState,
    OfferDouble,
    OfferResignation,
    PlayId,
    RejectResignation,
    Roll,
    SeatId,
    Side,
    StartGame,
    SubmitPlay,
    TakeDouble,
    WinLevel,
    legal_plays,
    play_graph,
)
from backgammon_protocol.commentary import (
    MAX_COMMENTARY_LENGTH,
    MAX_EVENT_COMMENTARY,
    MAX_SNAPSHOT_COMMENTARY,
    CommentaryKind,
    CommentaryView,
)
from backgammon_protocol.events import (
    CubeDroppedEvent,
    CubeOfferedEvent,
    CubeTakenEvent,
    DiceRolledEvent,
    GameStartedEvent,
    GameWonEvent,
    MatchCreatedEvent,
    MatchForfeitedEvent,
    MatchWonEvent,
    OpeningRolledEvent,
    PlayMadeEvent,
    ResignAcceptedEvent,
    ResignOfferedEvent,
    ResignRejectedEvent,
    TurnPassedEvent,
)
from backgammon_protocol.graph import MAX_MOVES, CheckerMoveView, PlayGraphView
from backgammon_protocol.mappers import play_graph_view
from backgammon_protocol.messages import (
    DECISION_ACTIONS,
    AckMessage,
    DecisionRequiredMessage,
    ErrorMessage,
    EventMessage,
    HelloMessage,
    OfferDoubleMessage,
    OfferResignMessage,
    PresenceMessage,
    ReadyMessage,
    RespondDoubleMessage,
    RespondResignMessage,
    RollMessage,
    SnapshotMessage,
    SubmitPlayMessage,
)
from backgammon_protocol.snapshot import (
    CheckerCounts,
    CubeView,
    GameView,
    MatchSnapshot,
    MatchView,
    ScoreView,
    SeatsView,
    SettingsView,
    UserView,
)
from backgammon_protocol.vocabulary import (
    COMMAND_TYPES,
    POSITION_ID_PATTERN,
    CommandType,
    CrawfordStatus,
    DecisionKind,
    ErrorCode,
    Phase,
    PresenceStatus,
    UserKind,
)
from backgammon_protocol.vocabulary import Side as WireSide
from backgammon_protocol.vocabulary import WinLevel as WireWinLevel

# --------------------------------------------------------------------- ids and values


def as_uuid7(value: int) -> UUID:
    """Return the UUIDv7 that ``value`` gives once its version and variant bits are set.

    Python 3.13 has no ``uuid.uuid7()`` and refuses ``UUID(int=..., version=7)``, so
    the bits are set as the standard library sets them for versions 1 to 5.
    """
    value &= ~(0xC000 << 48)
    value |= 0x8000 << 48  # the RFC 4122 variant
    value &= ~(0xF000 << 64)
    value |= 7 << 76  # version 7
    return UUID(int=value)


command_ids = st.integers(0, 2**128 - 1).map(as_uuid7)
"""Any UUIDv7."""

turn_ids = st.integers(0, 2**31)
"""Any turn id."""

seqs = st.integers(1, 2**31)
"""Any event's position in a log."""

sides = st.sampled_from(get_args(WireSide.__value__))
"""Either side's wire name."""

faces = st.sampled_from(DIE_FACES)
"""Any die face."""

two_dice = st.tuples(faces, faces)
"""Any roll, as the wire writes it."""

levels = st.sampled_from(get_args(WireWinLevel.__value__))
"""Any level of win or resignation."""

identifiers = st.from_regex(r"[A-Za-z0-9_-]{1,64}", fullmatch=True)
"""Any identifier: 1 to 64 URL-safe characters."""

texts = st.text(min_size=1, max_size=80)
"""Any non-empty text, such as an error's message."""

commentary_texts = st.from_regex(
    rf"[A-Za-z0-9 .,:;%'!?<>&-]{{1,{MAX_COMMENTARY_LENGTH}}}", fullmatch=True
)
"""Any line of plain text a bot may say: 1 to 200 characters, no controls."""

kinds_of_commentary = st.sampled_from(get_args(CommentaryKind.__value__))
"""Any kind of line a bot says."""

aware_datetimes = st.builds(
    lambda moment, minutes: moment.replace(tzinfo=timezone(timedelta(minutes=minutes))),
    st.datetimes(),
    st.integers(-(23 * 60 + 59), 23 * 60 + 59),
)
"""Any date and time with an offset in whole minutes, as ISO 8601 writes them."""

# --------------------------------------------------------------------- the match view

slot_counts = st.lists(st.integers(0, 15), min_size=26, max_size=26).map(tuple)
"""Any 26 counts; the wire does not check that they make a board."""

checker_counts = st.builds(CheckerCounts, white=slot_counts, black=slot_counts)
cube_values = st.sampled_from([2**power for power in range(16)])

settings_views = st.builds(
    SettingsView,
    length=st.none() | st.integers(1, 64),
    crawford=st.booleans(),
    jacoby=st.booleans(),
    max_cube=cube_values,
    variant=st.sampled_from(["standard", "sprint", "closed"]),
)
game_views = st.builds(
    GameView,
    board=checker_counts,
    turn=sides,
    cube=st.builds(CubeView, value=cube_values, owner=st.none() | sides),
    dice=st.none() | two_dice,
    position_id=st.from_regex(POSITION_ID_PATTERN, fullmatch=True),
)
match_views = st.builds(
    MatchView,
    settings=settings_views,
    phase=st.sampled_from(get_args(Phase.__value__)),
    score=st.builds(ScoreView, white=st.integers(0, 200), black=st.integers(0, 200)),
    game_number=st.integers(0, 200),
    crawford=st.sampled_from(get_args(CrawfordStatus.__value__)),
    game=st.none() | game_views,
    resignation=st.none() | levels,
    winner=st.none() | sides,
)
"""Any match view the wire accepts, consistent or not."""

user_views = st.builds(
    UserView,
    id=identifiers,
    display_name=st.text(min_size=1, max_size=64),
    kind=st.sampled_from(get_args(UserKind.__value__)),
)
match_snapshots = st.builds(
    MatchSnapshot,
    match_id=identifiers,
    seq=seqs,
    seats=st.builds(SeatsView, white=user_views, black=user_views),
    state=match_views,
)


def lines_at(seq: int) -> st.SearchStrategy[CommentaryView]:
    """Return a line a bot said with the event ``seq``."""
    return st.builds(
        CommentaryView,
        seq=st.just(seq),
        author=identifiers,
        side=sides,
        kind=kinds_of_commentary,
        text=commentary_texts,
    )


def commentary_of_an_event(seq: int) -> st.SearchStrategy[tuple[CommentaryView, ...]]:
    """Return the lines of one event: none, or up to the most an event carries."""
    return st.lists(lines_at(seq), max_size=MAX_EVENT_COMMENTARY).map(tuple)


@st.composite
def event_messages(draw: st.DrawFn) -> EventMessage:
    """Draw an ``event`` message whose commentary belongs to its event."""
    seq = draw(seqs)
    return EventMessage(
        type="event",
        seq=seq,
        event=draw(wire_events),
        state=draw(match_views),
        commentary=draw(commentary_of_an_event(seq)),
    )


@st.composite
def snapshot_messages(draw: st.DrawFn) -> SnapshotMessage:
    """Draw a ``snapshot`` message whose recent commentary is in order and not later."""
    snapshot = draw(match_snapshots)
    seq_of_lines = draw(
        st.lists(st.integers(1, snapshot.seq), max_size=MAX_SNAPSHOT_COMMENTARY)
    )
    lines = tuple(draw(lines_at(seq)) for seq in sorted(seq_of_lines))
    return SnapshotMessage(type="snapshot", snapshot=snapshot, commentary=lines)


# --------------------------------------------------------------------- events

checker_move_views = st.fixed_dictionaries(
    {
        "from": st.integers(1, 25),
        "to": st.integers(0, 24),
        "die": faces,
        "hit": st.booleans(),
    }
).map(CheckerMoveView.model_validate)

wire_events = st.one_of(
    st.builds(
        MatchCreatedEvent,
        type=st.just("match_created"),
        settings=settings_views,
        white=identifiers,
        black=identifiers,
    ),
    st.builds(
        GameStartedEvent,
        type=st.just("game_started"),
        number=st.integers(1, 200),
        score=st.builds(
            ScoreView, white=st.integers(0, 200), black=st.integers(0, 200)
        ),
        crawford=st.sampled_from(get_args(CrawfordStatus.__value__)),
    ),
    st.builds(
        OpeningRolledEvent,
        type=st.just("opening_rolled"),
        dice=two_dice,
        opener=st.none() | sides,
    ),
    st.builds(DiceRolledEvent, type=st.just("dice_rolled"), side=sides, dice=two_dice),
    st.builds(
        PlayMadeEvent,
        type=st.just("play_made"),
        side=sides,
        moves=st.lists(checker_move_views, max_size=MAX_MOVES).map(tuple),
    ),
    st.builds(TurnPassedEvent, type=st.just("turn_passed"), side=sides),
    st.builds(CubeOfferedEvent, type=st.just("cube_offered"), side=sides),
    st.builds(CubeTakenEvent, type=st.just("cube_taken"), side=sides),
    st.builds(CubeDroppedEvent, type=st.just("cube_dropped"), side=sides),
    st.builds(
        ResignOfferedEvent, type=st.just("resign_offered"), side=sides, level=levels
    ),
    st.builds(ResignAcceptedEvent, type=st.just("resign_accepted"), side=sides),
    st.builds(ResignRejectedEvent, type=st.just("resign_rejected"), side=sides),
    st.builds(
        GameWonEvent,
        type=st.just("game_won"),
        winner=sides,
        level=levels,
        points=st.integers(1, 3 * 2**15),
    ),
    st.builds(MatchWonEvent, type=st.just("match_won"), winner=sides),
    st.builds(MatchForfeitedEvent, type=st.just("match_forfeited"), side=sides),
)
"""Any event the wire accepts."""

# --------------------------------------------------------------------- messages

client_messages = st.one_of(
    st.builds(
        HelloMessage,
        type=st.just("hello"),
        protocol_version=st.integers(1, 1000),
        last_seq=st.integers(0, 2**31),
    ),
    st.builds(RollMessage, type=st.just("roll"), cmd_id=command_ids, turn_id=turn_ids),
    st.builds(
        SubmitPlayMessage,
        type=st.just("submit_play"),
        cmd_id=command_ids,
        turn_id=turn_ids,
        play_id=st.integers(0, 2000),
    ),
    st.builds(
        OfferDoubleMessage,
        type=st.just("offer_double"),
        cmd_id=command_ids,
        turn_id=turn_ids,
    ),
    st.builds(
        RespondDoubleMessage,
        type=st.just("respond_double"),
        cmd_id=command_ids,
        turn_id=turn_ids,
        response=st.sampled_from(["take", "drop"]),
    ),
    st.builds(
        OfferResignMessage,
        type=st.just("offer_resign"),
        cmd_id=command_ids,
        turn_id=turn_ids,
        level=levels,
    ),
    st.builds(
        RespondResignMessage,
        type=st.just("respond_resign"),
        cmd_id=command_ids,
        turn_id=turn_ids,
        accept=st.booleans(),
    ),
    st.builds(
        ReadyMessage, type=st.just("ready"), cmd_id=command_ids, turn_id=turn_ids
    ),
)
"""Any message a client may send."""


def graphs_of_rolls() -> st.SearchStrategy[PlayGraphView]:
    """Return the wire graphs of random positions and rolls, built by the engine."""
    return st.builds(
        lambda position, dice: play_graph_view(
            play_graph(position[0], position[1], dice)
        ),
        positions(),
        dice_rolls,
    )


@st.composite
def decisions(draw: st.DrawFn) -> DecisionRequiredMessage:
    """Draw a consistent decision: its kind's own action, some of the others, and a
    graph of a real roll for a play."""
    kind: DecisionKind = draw(st.sampled_from(list(DECISION_ACTIONS)))
    own, *others = DECISION_ACTIONS[kind]
    chosen = (
        {own, *draw(st.lists(st.sampled_from(others), unique=True))}
        if others
        else {own}
    )
    actions: tuple[CommandType, ...] = tuple(
        action for action in COMMAND_TYPES if action in chosen
    )
    return DecisionRequiredMessage(
        type="decision_required",
        turn_id=draw(turn_ids),
        side=draw(sides),
        kind=kind,
        actions=actions,
        graph=draw(graphs_of_rolls()) if kind == "play" else None,
        deadline=draw(st.none() | aware_datetimes),
    )


server_messages = st.one_of(
    decisions(),
    st.builds(
        AckMessage, type=st.just("ack"), cmd_id=command_ids, duplicate=st.booleans()
    ),
    st.builds(
        ErrorMessage,
        type=st.just("error"),
        cmd_id=st.none() | command_ids,
        code=st.sampled_from(get_args(ErrorCode.__value__)),
        message=texts,
    ),
    st.builds(
        PresenceMessage,
        type=st.just("presence"),
        white=st.sampled_from(get_args(PresenceStatus.__value__)),
        black=st.sampled_from(get_args(PresenceStatus.__value__)),
    ),
    event_messages(),
    snapshot_messages(),
)
"""Any message the server may send; the decisions carry graphs of real rolls."""

# --------------------------------------------------------------------- match walks

WALK_SETTINGS: Final = (FIVE_POINTS, THREE_POINTS, ONE_POINT, MONEY, JACOBY)
"""The matches a walk plays: matches of 5, 3 and 1 points, and money sessions."""

MAX_WALK_STEPS: Final = 40
"""The most commands a walk sends after creating its match."""


def engine_commands(command_type: CommandType, side: Side, dice: Dice) -> list[Command]:
    """Return the engine commands a seat may mean by ``command_type``, one per answer.

    A play is represented by play 0 and a resignation by a single game: the decider
    accepts them exactly when it accepts the type at all.

    :param command_type: The wire's command type.
    :param side: The side that sends it.
    :param dice: Dice for the commands that carry some.
    """
    builders: dict[CommandType, Callable[[], list[Command]]] = {
        "roll": lambda: [Roll(side=side, dice=dice)],
        "submit_play": lambda: [SubmitPlay(side=side, play_id=PlayId(0))],
        "offer_double": lambda: [OfferDouble(side=side)],
        "respond_double": lambda: [TakeDouble(side=side), DropDouble(side=side)],
        "offer_resign": lambda: [OfferResignation(side=side, level=WinLevel.SINGLE)],
        "respond_resign": lambda: [
            AcceptResignation(side=side),
            RejectResignation(side=side),
        ],
        "ready": lambda: [StartGame(opening=dice)],
    }
    return builders[command_type]()


def accepted(state: MatchState, command: Command) -> bool:
    """Tell whether the decider accepts ``command`` in ``state``."""
    try:
        DECIDER.decide(state, command)
    except IllegalCommandError:
        return False
    return True


def accepted_types(
    state: MatchState, side: Side, dice: Dice
) -> tuple[CommandType, ...]:
    """Return the command types the decider accepts from ``side``, canonically."""
    return tuple(
        command_type
        for command_type in COMMAND_TYPES
        if any(
            accepted(state, command)
            for command in engine_commands(command_type, side, dice)
        )
    )


@st.composite
def match_walks(draw: st.DrawFn) -> list[tuple[Event, MatchState]]:
    """Draw a walk through a match: every event, with the match after it.

    The walk creates a match, then sends up to :data:`MAX_WALK_STEPS` commands, each
    drawn among those the decider accepts from either side, with drawn dice, play ids
    and resignation levels. A forfeit is never drawn, since it ends the match at once;
    the unit tests cover it.
    """
    settings: MatchSettings = draw(st.sampled_from(WALK_SETTINGS))
    command: Command = CreateMatch(
        settings=settings, white=SeatId("u-alice"), black=SeatId("bot-random")
    )
    walk: list[tuple[Event, MatchState]] = []
    state: MatchState | None = None
    for _ in range(MAX_WALK_STEPS + 1):
        for event in DECIDER.decide(state, command):
            state = DECIDER.evolve(state, event)
            walk.append((event, state))
        assert state is not None
        dice = Dice(*draw(two_dice))
        options = [
            candidate
            for command_type in COMMAND_TYPES
            for side in Side
            for candidate in engine_commands(command_type, side, dice)
            if accepted(state, candidate)
        ]
        if not options:
            break
        command = _with_drawn_arguments(draw, draw(st.sampled_from(options)), state)
    return walk


def _with_drawn_arguments(
    draw: st.DrawFn, command: Command, state: MatchState
) -> Command:
    """Draw the play id of a play, or the level of a resignation; keep the rest."""
    match command:
        case SubmitPlay(side=side):
            game = state.game
            assert game is not None
            assert game.dice is not None
            count = len(legal_plays(game.board, side, game.dice))
            return SubmitPlay(
                side=side, play_id=PlayId(draw(st.integers(0, count - 1)))
            )
        case OfferResignation(side=side):
            return OfferResignation(side=side, level=draw(st.sampled_from(WinLevel)))
        case _:
            return command
