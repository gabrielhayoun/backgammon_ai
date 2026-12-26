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
- :class:`GetParticipation`, :class:`GetWatching` and :class:`CatchUp`: a participant's
  or a watcher's place in its match, and what it missed, for the match's live channel;
- :class:`StartExhibition` and :class:`ListExhibitions`: the arena's matches between two
  bots of the catalogue, which anyone may watch and read (BG-67).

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
    require_viewer,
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
    DIFFICULTIES,
    BotCommentary,
    BotRating,
    BotSeating,
    Catalogue,
    CatalogueBot,
    CatalogueListing,
    Difficulty,
    FixedSeating,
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
from backgammon_server.application.commentary import (
    COMMENTARY_KINDS,
    MAX_COMMENTARY_LENGTH,
    RECENT_COMMENTARY,
    Commentary,
    Remark,
    analysis_line,
    clean_commentary,
    is_plain,
    number_remarks,
    remark_of,
)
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
from backgammon_server.application.exhibitions import (
    DEFAULT_ARENA_MATCHES,
    DEFAULT_EXHIBITION_LIMIT,
    DEFAULT_PAID_EXHIBITIONS,
    EXHIBITION_ACTIVE_WITHIN,
    MAX_EXHIBITION_LIMIT,
    MAX_EXHIBITIONS_PER_GUEST,
    Exhibition,
    ExhibitionLimits,
    ExhibitionSeat,
    ListExhibitions,
    NewExhibition,
    StartExhibition,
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
from backgammon_server.application.llm_guards import (
    SWITCH_REFRESH,
    DailyBudget,
    FallbackNotice,
    GuardRefusal,
    KillSwitch,
    LlmGuard,
    NoticeReason,
    NoticeSink,
    Reservation,
    UsageRecorder,
    day_of,
    switch_value,
)
from backgammon_server.application.llm_usage import (
    CALL_OUTCOMES,
    LLM_KILL_SWITCH,
    CallOutcome,
    LlmUsage,
    OperatorSetting,
    TokenCounts,
    UsageTotal,
)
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
from backgammon_server.application.operator_llm import (
    CleanUpLlmUsage,
    LlmStatus,
    ReadLlmStatus,
    SetLlmSwitch,
)
from backgammon_server.application.participation import (
    GetParticipation,
    GetWatching,
    Participation,
)
from backgammon_server.application.ports import (
    BotTokenRepository,
    Clock,
    DecisionNotifier,
    DiceSource,
    EventPublisher,
    IdSource,
    LlmUsageStore,
    MatchRepository,
    OperatorSettingsStore,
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
    MAX_METERED_MATCHES_IN_PROGRESS,
    AgainstBot,
    HotSeat,
    NewMatch,
    Opponent,
    StartMatch,
    check_metered_limit,
    players_of,
    record_new_match,
    seat_difficulty,
)
from backgammon_server.application.summaries import summarise
from backgammon_server.application.verify_bot_token import VerifyBotToken

__all__ = [
    "ACTIVE_WITHIN",
    "CALL_OUTCOMES",
    "COMMENTARY_KINDS",
    "DEFAULT_ARENA_MATCHES",
    "DEFAULT_EXHIBITION_LIMIT",
    "DEFAULT_IDLE_TIMEOUT",
    "DEFAULT_PAGE_SIZE",
    "DEFAULT_PAID_EXHIBITIONS",
    "DEFAULT_REPLAY_LIMIT",
    "DEFAULT_SESSION_LIFETIME",
    "DEFAULT_SESSION_RENEWAL",
    "DIFFICULTIES",
    "EXHIBITION_ACTIVE_WITHIN",
    "LAST_USED_GRANULARITY",
    "LLM_KILL_SWITCH",
    "MAX_BOT_MATCHES_IN_PROGRESS",
    "MAX_COMMENTARY_LENGTH",
    "MAX_EXHIBITIONS_PER_GUEST",
    "MAX_EXHIBITION_LIMIT",
    "MAX_MATCHES_IN_PROGRESS",
    "MAX_MATCH_LENGTH",
    "MAX_METERED_MATCHES_IN_PROGRESS",
    "MAX_NAME_LENGTH",
    "MAX_OPENING_ROLLS",
    "MAX_PAGE_SIZE",
    "MAX_REPLAY_LIMIT",
    "RECENT_COMMENTARY",
    "SWITCH_REFRESH",
    "ActingSeat",
    "AgainstBot",
    "AgentSeat",
    "AnalysisPosition",
    "AnswerDouble",
    "AnswerResignation",
    "ApplicationError",
    "AuthenticatedBot",
    "AuthenticationError",
    "BotCommentary",
    "BotEntry",
    "BotMatchLine",
    "BotMatchPage",
    "BotMatchReport",
    "BotNotFoundError",
    "BotRating",
    "BotRetiredError",
    "BotSeating",
    "BotToken",
    "BotTokenId",
    "BotTokenNotFoundError",
    "BotTokenRepository",
    "BotUnavailableError",
    "CallOutcome",
    "Catalogue",
    "CatalogueBot",
    "CatalogueListing",
    "CatchUp",
    "ChoosePlay",
    "CleanUpGuests",
    "CleanUpLlmUsage",
    "CleanUpReport",
    "ClientSeat",
    "Clock",
    "CmdId",
    "Commentary",
    "ConflictError",
    "CreateGuest",
    "DailyBudget",
    "DecisionNotifier",
    "DiceSource",
    "Difficulty",
    "Double",
    "DuplicateCommandError",
    "DuplicateIdError",
    "EventPublisher",
    "Exhibition",
    "ExhibitionLimits",
    "ExhibitionSeat",
    "FallbackNotice",
    "FixedSeating",
    "FoldedEvent",
    "GetBotMatch",
    "GetMatchReplay",
    "GetMatchSnapshot",
    "GetParticipation",
    "GetWatching",
    "GuardRefusal",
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
    "KillSwitch",
    "LimitReachedError",
    "ListBotCatalogue",
    "ListBotDecisions",
    "ListBotMatches",
    "ListBots",
    "ListExhibitions",
    "ListMyMatches",
    "LlmGuard",
    "LlmStatus",
    "LlmUsage",
    "LlmUsageStore",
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
    "NewExhibition",
    "NewMatch",
    "NewToken",
    "NotAParticipantError",
    "NotFoundError",
    "NoticeReason",
    "NoticeSink",
    "OperatorMatch",
    "OperatorSetting",
    "OperatorSettingsStore",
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
    "ReadLlmStatus",
    "RecordedEvent",
    "RegisterBot",
    "Remark",
    "RemovedGuests",
    "Reservation",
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
    "SetLlmSwitch",
    "SetUpBotMatch",
    "SideChances",
    "StaleTurnError",
    "StartBotMatch",
    "StartExhibition",
    "StartMatch",
    "StartNextGame",
    "TokenCounts",
    "TokenHash",
    "TokenSource",
    "TooManyMatchesError",
    "TurnAction",
    "TurnCommand",
    "TurnId",
    "TurnOutcome",
    "UnitOfWork",
    "UnitOfWorkFactory",
    "UsageRecorder",
    "UsageTotal",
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
    "analysis_line",
    "check_metered_limit",
    "clean_commentary",
    "day_of",
    "fold_events",
    "is_plain",
    "load_match",
    "load_players",
    "newest_first",
    "number_remarks",
    "owed_decisions",
    "players_of",
    "position_to_analyse",
    "record_new_match",
    "remark_of",
    "require_bot_player",
    "require_human_player",
    "require_participant",
    "require_player",
    "require_reader",
    "require_viewer",
    "seat_difficulty",
    "seat_of",
    "side_for",
    "summarise",
    "switch_value",
]
