"""The server's application layer: use cases, the ports they need, and their values.

It sees engine types and its own value objects only: never a protocol model, JSON, a
web framework or a database (ADR-002). Storage, dice, time, ids and event delivery reach
it through the ports in :mod:`~backgammon_server.application.ports`, which the
infrastructure implements and the composition root wires in.

The use cases, one class each:

- :class:`CreateGuest` and :class:`ResolvePrincipal`: who acts;
- :class:`StartMatch`: a match against a bot, or in hot-seat;
- :class:`HandleTurnCommand`: every seat's action, as one unit of work;
- :class:`GetMatchSnapshot`: the match as it stands.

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
from backgammon_server.application.get_match_snapshot import GetMatchSnapshot
from backgammon_server.application.handle_turn_command import (
    MAX_OPENING_ROLLS,
    HandleTurnCommand,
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
from backgammon_server.application.loading import LoadedMatch, load_match
from backgammon_server.application.matches import (
    MatchRecord,
    MatchSnapshot,
    Player,
    RecordedEvent,
    Seats,
)
from backgammon_server.application.ports import (
    Clock,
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
from backgammon_server.application.start_match import (
    AgainstBot,
    HotSeat,
    NewMatch,
    Opponent,
    StartMatch,
)

__all__ = [
    "DEFAULT_SESSION_LIFETIME",
    "MAX_OPENING_ROLLS",
    "AgainstBot",
    "AnswerDouble",
    "AnswerResignation",
    "ApplicationError",
    "AuthenticationError",
    "BotNotFoundError",
    "ChoosePlay",
    "Clock",
    "CmdId",
    "ConflictError",
    "CreateGuest",
    "DiceSource",
    "Double",
    "DuplicateCommandError",
    "DuplicateIdError",
    "EventPublisher",
    "GetMatchSnapshot",
    "GuestSession",
    "HandleTurnCommand",
    "HotSeat",
    "IdSource",
    "LoadedMatch",
    "MatchId",
    "MatchNotFoundError",
    "MatchRecord",
    "MatchRepository",
    "MatchSnapshot",
    "NewMatch",
    "NotAParticipantError",
    "NotFoundError",
    "Opponent",
    "PermissionDeniedError",
    "Player",
    "Principal",
    "RecordedEvent",
    "Resign",
    "ResolvePrincipal",
    "Role",
    "RoleRequiredError",
    "RollDice",
    "Seats",
    "Session",
    "SessionExpiredError",
    "SessionId",
    "SessionNotFoundError",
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
    "acting_side",
    "load_match",
    "require_human_player",
    "require_participant",
    "require_player",
    "require_reader",
    "side_for",
]
