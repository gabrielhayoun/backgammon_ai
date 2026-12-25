"""The server's application layer: use cases, the ports they need, and their values.

It sees engine types and its own value objects only: never a protocol model, JSON, a
web framework or a database (ADR-002). Storage, dice, time, ids and event delivery reach
it through the ports in :mod:`~backgammon_server.application.ports`, which the
infrastructure implements and the composition root wires in.

The use cases, one class each:

- :class:`CreateGuest` and :class:`ResolvePrincipal`: who acts, a guest behind a session
  that slides while it is used (:class:`SessionPolicy`), and :class:`CleanUpGuests`, the
  operator's removal of the guests that never played (BG-52);
- :class:`VerifyBotToken`: the bot behind a presented token, for the Bot API; and the
  operator's own use cases, wired into the server's command line and no route:
  :class:`RegisterBot`, :class:`IssueBotToken`, :class:`ListBots` and
  :class:`RevokeBotToken` (BG-49);
- :class:`StartMatch`: a match against a bot of the catalogue, or in hot-seat, with a
  limit on a guest's matches against bots in progress; :class:`ListBotCatalogue`, the
  built-in bots in order of strength (BG-63);
- :class:`StartBotMatch` and :class:`ListBotDecisions`: the Bot API's own, an outside
  bot's match against a built-in bot, and the decisions a bot owes across its matches
  (BG-50); :class:`ListBotMatches` and :class:`GetBotMatch`, a bot's list of its matches
  and one in detail (BG-60); and the operator's :class:`SetUpBotMatch`, wired into the
  command line like the other operator use cases;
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
    require_bot_player,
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
from backgammon_server.application.analysis import (
    analyse_frames,
    analyse_state,
    position_to_analyse,
)
from backgammon_server.application.bot_decisions import ListBotDecisions, owed_decisions
from backgammon_server.application.bot_matches import (
    BotMatchLine,
    BotMatchPage,
    BotMatchReport,
)
from backgammon_server.application.bot_tokens import (
    LAST_USED_GRANULARITY,
    AuthenticatedBot,
    BotToken,
    IssuedToken,
    NewToken,
)
from backgammon_server.application.catalogue import (
    BotRating,
    Catalogue,
    CatalogueBot,
    CatalogueListing,
    Difficulty,
    ListBotCatalogue,
    PubEvalRecord,
    RatingsRun,
    SeatOptions,
    seat_of,
)
from backgammon_server.application.catch_up import (
    CatchUp,
    FoldedEvent,
    MissedEvents,
    fold_events,
)
from backgammon_server.application.chances import (
    AnalysisPosition,
    PositionAnalysis,
    SideChances,
)
from backgammon_server.application.clean_up_guests import CleanUpGuests, CleanUpReport
from backgammon_server.application.create_guest import CreateGuest, GuestSession
from backgammon_server.application.errors import (
    ApplicationError,
    AuthenticationError,
    BotNotFoundError,
    BotRetiredError,
    BotTokenNotFoundError,
    BotUnavailableError,
    ConflictError,
    DuplicateCommandError,
    DuplicateIdError,
    InvalidBotMatchError,
    InvalidBotNameError,
    InvalidBotTokenError,
    LimitReachedError,
    MatchNotFoundError,
    MatchSessionClosedError,
    NotAParticipantError,
    NotFoundError,
    OriginNotAllowedError,
    PermissionDeniedError,
    RateLimitedError,
    RevokedBotTokenError,
    RoleRequiredError,
    SessionExpiredError,
    SessionNotFoundError,
    StaleTurnError,
    TooManyMatchesError,
    UserNotFoundError,
    VersionConflictError,
)
from backgammon_server.application.get_bot_match import GetBotMatch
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
    DEFAULT_SESSION_LIFETIME,
    DEFAULT_SESSION_RENEWAL,
    Principal,
    RemovedGuests,
    ResolvedSession,
    Role,
    Session,
    SessionGrant,
    SessionPolicy,
    User,
    UserKind,
)
from backgammon_server.application.ids import (
    BotTokenId,
    CmdId,
    MatchId,
    SessionId,
    TokenHash,
    TurnId,
    UserId,
)
from backgammon_server.application.list_bot_matches import ListBotMatches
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
from backgammon_server.application.operator_bots import (
    MAX_NAME_LENGTH,
    BotEntry,
    IssueBotToken,
    ListBots,
    RegisterBot,
    RevokeBotToken,
)
from backgammon_server.application.participation import (
    GetParticipation,
    Participation,
)
from backgammon_server.application.ports import (
    BotTokenRepository,
    Clock,
    DecisionNotifier,
    DiceSource,
    EventPublisher,
    IdSource,
    MatchRepository,
    PositionAnalyser,
    RateLimiter,
    SessionHasher,
    SessionRepository,
    TokenSource,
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
from backgammon_server.application.set_up_bot_match import (
    MAX_MATCH_LENGTH,
    OperatorMatch,
    SetUpBotMatch,
)
from backgammon_server.application.start_bot_match import (
    MAX_MATCHES_IN_PROGRESS,
    StartBotMatch,
)
from backgammon_server.application.start_match import (
    ACTIVE_WITHIN,
    MAX_BOT_MATCHES_IN_PROGRESS,
    AgainstBot,
    HotSeat,
    NewMatch,
    Opponent,
    StartMatch,
    players_of,
    record_new_match,
)
from backgammon_server.application.summaries import summarise
from backgammon_server.application.verify_bot_token import VerifyBotToken

__all__ = [
    "ACTIVE_WITHIN",
    "DEFAULT_IDLE_TIMEOUT",
    "DEFAULT_PAGE_SIZE",
    "DEFAULT_REPLAY_LIMIT",
    "DEFAULT_SESSION_LIFETIME",
    "DEFAULT_SESSION_RENEWAL",
    "LAST_USED_GRANULARITY",
    "MAX_BOT_MATCHES_IN_PROGRESS",
    "MAX_MATCHES_IN_PROGRESS",
    "MAX_MATCH_LENGTH",
    "MAX_NAME_LENGTH",
    "MAX_OPENING_ROLLS",
    "MAX_PAGE_SIZE",
    "MAX_REPLAY_LIMIT",
    "ActingSeat",
    "AgainstBot",
    "AgentSeat",
    "AnalysisPosition",
    "AnswerDouble",
    "AnswerResignation",
    "ApplicationError",
    "AuthenticatedBot",
    "AuthenticationError",
    "BotEntry",
    "BotMatchLine",
    "BotMatchPage",
    "BotMatchReport",
    "BotNotFoundError",
    "BotRating",
    "BotRetiredError",
    "BotToken",
    "BotTokenId",
    "BotTokenNotFoundError",
    "BotTokenRepository",
    "BotUnavailableError",
    "Catalogue",
    "CatalogueBot",
    "CatalogueListing",
    "CatchUp",
    "ChoosePlay",
    "CleanUpGuests",
    "CleanUpReport",
    "ClientSeat",
    "Clock",
    "CmdId",
    "ConflictError",
    "CreateGuest",
    "DecisionNotifier",
    "DiceSource",
    "Difficulty",
    "Double",
    "DuplicateCommandError",
    "DuplicateIdError",
    "EventPublisher",
    "FoldedEvent",
    "GetBotMatch",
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
    "InvalidBotMatchError",
    "InvalidBotNameError",
    "InvalidBotTokenError",
    "IssueBotToken",
    "IssuedToken",
    "LimitReachedError",
    "ListBotCatalogue",
    "ListBotDecisions",
    "ListBotMatches",
    "ListBots",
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
    "NewToken",
    "NotAParticipantError",
    "NotFoundError",
    "OperatorMatch",
    "Opponent",
    "OriginNotAllowedError",
    "Participation",
    "PendingDecision",
    "PermissionDeniedError",
    "Player",
    "PositionAnalyser",
    "PositionAnalysis",
    "Principal",
    "PubEvalRecord",
    "RateLimitedError",
    "RateLimiter",
    "RatingsRun",
    "RecordedEvent",
    "RegisterBot",
    "RemovedGuests",
    "Resign",
    "ResolvePrincipal",
    "ResolvedSession",
    "RevokeBotToken",
    "RevokedBotTokenError",
    "Role",
    "RoleRequiredError",
    "RollDice",
    "Seat",
    "SeatOptions",
    "Seats",
    "Session",
    "SessionExpiredError",
    "SessionGrant",
    "SessionHasher",
    "SessionId",
    "SessionNotFoundError",
    "SessionPolicy",
    "SessionPorts",
    "SessionRepository",
    "SetUpBotMatch",
    "SideChances",
    "StaleTurnError",
    "StartBotMatch",
    "StartMatch",
    "StartNextGame",
    "TokenHash",
    "TokenSource",
    "TooManyMatchesError",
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
    "VerifyBotToken",
    "VersionConflictError",
    "acting_seats",
    "acting_side",
    "agent_action",
    "analyse_frames",
    "analyse_state",
    "fold_events",
    "load_match",
    "load_players",
    "newest_first",
    "owed_decisions",
    "players_of",
    "position_to_analyse",
    "record_new_match",
    "require_bot_player",
    "require_human_player",
    "require_participant",
    "require_player",
    "require_reader",
    "seat_of",
    "side_for",
    "summarise",
]
