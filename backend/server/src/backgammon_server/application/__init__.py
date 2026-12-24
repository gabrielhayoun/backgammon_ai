"""The server's application layer: use cases, the ports they need, and their values.

It sees engine types and its own value objects only: never a protocol model, JSON, a
web framework or a database (ADR-002). Storage, dice, time, ids and event delivery reach
it through the ports in :mod:`~backgammon_server.application.ports`, which the
infrastructure implements and the composition root wires in.

The use cases, one class each:

- :class:`CreateGuest` and :class:`ResolvePrincipal`: who acts;
- :class:`StartMatch`: a match against a bot, or in hot-seat;
- :class:`HandleTurnCommand`: every seat's action, as one unit of work;
- :class:`GetMatchSnapshot`: the match as it stands;
- :class:`ListMyMatches` and :class:`GetMatchReplay`: a guest's own history, and the
  replay of any of its matches, event by event (BG-44);
- :class:`GetParticipation` and :class:`CatchUp`: a participant's place in its match,
  and what it missed, for the match's live channel.

Every command of an active match goes through its single writer, a
:class:`MatchSession`, which tells the seat that must act what it must decide, and asks
the bots' agents for theirs; :class:`MatchSessions` builds the sessions from the store
on first use, and stops them at shutdown.

Every public name of the layer's modules is importable from the package itself.
"""

from backgammon_server.application.access import (
    require_human_player,
    require_participant,
    require_player,
    require_reader,
    side_for,
)
from backgammon_server.application.actions import (
    AnswerDouble,
    AnswerResignation,
    ChoosePlay,
    Double,
    Resign,
    RollDice,
    StartNextGame,
    TurnAction,
    TurnCommand,
    TurnOutcome,
    acting_side,
)
from backgammon_server.application.catch_up import (
    CatchUp,
    FoldedEvent,
    MissedEvents,
    fold_events,
)
from backgammon_server.application.create_guest import (
    DEFAULT_SESSION_LIFETIME,
    CreateGuest,
    GuestSession,
)
from backgammon_server.application.errors import (
    ApplicationError,
    AuthenticationError,
    BotNotFoundError,
    ConflictError,
    DuplicateCommandError,
    DuplicateIdError,
    MatchNotFoundError,
    MatchSessionClosedError,
    NotAParticipantError,
    NotFoundError,
    PermissionDeniedError,
    RoleRequiredError,
    SessionExpiredError,
    SessionNotFoundError,
    StaleTurnError,
    UserNotFoundError,
    VersionConflictError,
)
from backgammon_server.application.get_match_replay import (
    DEFAULT_REPLAY_LIMIT,
    MAX_REPLAY_LIMIT,
    GetMatchReplay,
    MatchReplay,
)
from backgammon_server.application.get_match_snapshot import GetMatchSnapshot
from backgammon_server.application.handle_turn_command import (
    MAX_OPENING_ROLLS,
    HandleTurnCommand,
)
from backgammon_server.application.history import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    HistoryCursor,
    HistoryEntry,
    HistoryPage,
    MatchResult,
    MatchSummary,
    newest_first,
)
from backgammon_server.application.identity import (
    Principal,
    Role,
    Session,
    User,
    UserKind,
)
from backgammon_server.application.ids import (
    CmdId,
    MatchId,
    SessionId,
    TurnId,
    UserId,
)
from backgammon_server.application.list_my_matches import ListMyMatches
from backgammon_server.application.loading import (
    LoadedMatch,
    load_match,
    load_players,
)
from backgammon_server.application.match_session import MatchSession, SessionPorts
from backgammon_server.application.match_sessions import (
    DEFAULT_IDLE_TIMEOUT,
    MatchSessions,
)
from backgammon_server.application.matches import (
    MatchRecord,
    MatchSnapshot,
    Player,
    RecordedEvent,
    Seats,
)
from backgammon_server.application.participation import (
    GetParticipation,
    Participation,
)
from backgammon_server.application.ports import (
    Clock,
    DecisionNotifier,
    DiceSource,
    EventPublisher,
    IdSource,
    MatchRepository,
    SessionRepository,
    UnitOfWork,
    UnitOfWorkFactory,
    UserRepository,
)
from backgammon_server.application.resolve_principal import ResolvePrincipal
from backgammon_server.application.seats import (
    ActingSeat,
    AgentSeat,
    ClientSeat,
    MatchSeats,
    PendingDecision,
    Seat,
    acting_seats,
    agent_action,
)
from backgammon_server.application.start_match import (
    AgainstBot,
    HotSeat,
    NewMatch,
    Opponent,
    StartMatch,
)

__all__ = [
    "DEFAULT_IDLE_TIMEOUT",
    "DEFAULT_PAGE_SIZE",
    "DEFAULT_REPLAY_LIMIT",
    "DEFAULT_SESSION_LIFETIME",
    "MAX_OPENING_ROLLS",
    "MAX_PAGE_SIZE",
    "MAX_REPLAY_LIMIT",
    "ActingSeat",
    "AgainstBot",
    "AgentSeat",
    "AnswerDouble",
    "AnswerResignation",
    "ApplicationError",
    "AuthenticationError",
    "BotNotFoundError",
    "CatchUp",
    "ChoosePlay",
    "ClientSeat",
    "Clock",
    "CmdId",
    "ConflictError",
    "CreateGuest",
    "DecisionNotifier",
    "DiceSource",
    "Double",
    "DuplicateCommandError",
    "DuplicateIdError",
    "EventPublisher",
    "FoldedEvent",
    "GetMatchReplay",
    "GetMatchSnapshot",
    "GetParticipation",
    "GuestSession",
    "HandleTurnCommand",
    "HistoryCursor",
    "HistoryEntry",
    "HistoryPage",
    "HotSeat",
    "IdSource",
    "ListMyMatches",
    "LoadedMatch",
    "MatchId",
    "MatchNotFoundError",
    "MatchRecord",
    "MatchReplay",
    "MatchRepository",
    "MatchResult",
    "MatchSeats",
    "MatchSession",
    "MatchSessionClosedError",
    "MatchSessions",
    "MatchSnapshot",
    "MatchSummary",
    "MissedEvents",
    "NewMatch",
    "NotAParticipantError",
    "NotFoundError",
    "Opponent",
    "Participation",
    "PendingDecision",
    "PermissionDeniedError",
    "Player",
    "Principal",
    "RecordedEvent",
    "Resign",
    "ResolvePrincipal",
    "Role",
    "RoleRequiredError",
    "RollDice",
    "Seat",
    "Seats",
    "Session",
    "SessionExpiredError",
    "SessionId",
    "SessionNotFoundError",
    "SessionPorts",
    "SessionRepository",
    "StaleTurnError",
    "StartMatch",
    "StartNextGame",
    "TurnAction",
    "TurnCommand",
    "TurnId",
    "TurnOutcome",
    "UnitOfWork",
    "UnitOfWorkFactory",
    "User",
    "UserId",
    "UserKind",
    "UserNotFoundError",
    "UserRepository",
    "VersionConflictError",
    "acting_seats",
    "acting_side",
    "agent_action",
    "fold_events",
    "load_match",
    "load_players",
    "newest_first",
    "require_human_player",
    "require_participant",
    "require_player",
    "require_reader",
    "side_for",
]
