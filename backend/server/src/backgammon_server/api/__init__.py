"""The server's delivery layer: the REST API v1 and the live match channels (ADR-002).

FastAPI is only a delivery layer here. Each route resolves who is asking from the
session cookie, turns the protocol's request body into an application value, calls one
use case and turns its result into a protocol model: the use cases check every seat and
role, and the routes hold no rule.

- :mod:`~backgammon_server.api.app`: :func:`create_api`, which builds the app over the
  wired use cases (:class:`RestUseCases`);
- :mod:`~backgammon_server.api.sessions`: the session cookie, and the principal behind
  it, counted against the user's rate; :mod:`~backgammon_server.api.renewal`, the
  middleware that writes the cookie again when a session slides;
  :mod:`~backgammon_server.api.request_log`, the outermost layer, which gives each
  request and socket its ids and writes the request line (BG-73);
- :mod:`~backgammon_server.api.origins` and :mod:`~backgammon_server.api.limits`: the
  pages that may change something with a guest's cookie, and the abuse limits (BG-52);
- :mod:`~backgammon_server.api.errors`: every error to a status and a stable code;
- :mod:`~backgammon_server.api.views`: application values to wire values;
- :mod:`~backgammon_server.api.paths`: where everything lives, under ``/api/v1`` and
  ``/ws``;
- :mod:`~backgammon_server.api.metrics`: ``GET /metrics``, the Prometheus text format,
  off unless asked and behind a token outside development (BG-74);
- one router per resource: :mod:`~backgammon_server.api.health`,
  :mod:`~backgammon_server.api.identity` (guest sessions and the current user),
  :mod:`~backgammon_server.api.catalogue` (the built-in bots, BG-63),
  :mod:`~backgammon_server.api.matches` and :mod:`~backgammon_server.api.history`
  (a guest's own matches, and the replay of each; its page cursors are
  :mod:`~backgammon_server.api.cursors`) and :mod:`~backgammon_server.api.arena`
  (exhibitions between two bots, BG-67).

The live channel of a match, ``/ws/matches/{match_id}`` (BG-24), is a WebSocket:

- :mod:`~backgammon_server.api.channels`: :class:`MatchChannels`, the handshake, the
  fan-out of events and decisions, the presence of the seats, and the admission and the
  bounds of the watchers of an exhibition (BG-67);
- :mod:`~backgammon_server.api.connection`: one participant's, or one watcher's, socket,
  its reader, its sender, its bounded queue and its close codes;
- :mod:`~backgammon_server.api.feed`: one connection's view of its match's log;
- :mod:`~backgammon_server.api.commands`: frames to turn commands, and their answers.

The Bot API (BG-50) lets outside bots play with a Bearer token the operator issued:

- :mod:`~backgammon_server.api.bearer`: the token, and the bot behind it;
- :mod:`~backgammon_server.api.bots`: its REST routes under ``/api/v1/bot``, and its
  socket ``/ws/bot``;
- :mod:`~backgammon_server.api.bot_channels`: :class:`BotChannels`, its live side;
- :mod:`~backgammon_server.api.bot_feed`: the decisions each bot owes, as they arise,
  which its socket and its waiting polls follow;
- :mod:`~backgammon_server.api.bot_connection`: one bot's socket to all its matches.

Beside them, :mod:`~backgammon_server.api.spa` serves the built single-page app from the
same process (BG-29): its files, and ``index.html`` for its routes.

Only the composition root, :mod:`backgammon_server.main`, imports this package, and the
package imports no adapter: import-linter keeps both in ``make lint``. Every public name
of its modules is importable from the package itself.
"""

from backgammon_server.api.app import (
    API_TITLE,
    ArenaUseCases,
    RestUseCases,
    create_api,
)
from backgammon_server.api.arena import arena_router
from backgammon_server.api.bearer import (
    BOT_SCHEME,
    authenticate_bot,
    bearer_secret,
    bot_dependency,
    count_call,
)
from backgammon_server.api.bot_channels import BotChannels, BotUseCases
from backgammon_server.api.bot_connection import (
    REFUSED_BOT_REASON,
    TOKEN_CHECK_INTERVAL,
    BotConnection,
    BotConnectionPorts,
)
from backgammon_server.api.bot_feed import BotFeed, DecisionSubscriber
from backgammon_server.api.bots import MAX_WAIT, bot_router, read_command_as_json
from backgammon_server.api.catalogue import catalogue_router
from backgammon_server.api.channels import (
    MAX_WATCHERS_PER_CLIENT,
    MAX_WATCHERS_PER_MATCH,
    ChannelUseCases,
    MatchChannels,
    match_channel_router,
    presence_of,
)
from backgammon_server.api.commands import (
    ack_message,
    bot_ack_message,
    bot_error_message,
    bot_hello_first_message,
    error_message,
    hello_first_message,
    invalid_frame_message,
    turn_command,
    unsupported_version_message,
    watcher_command_message,
    welcome_message,
)
from backgammon_server.api.connection import (
    ABNORMAL_CLOSE,
    MAX_FRAME_SIZE,
    SEND_QUEUE_LIMIT,
    ChannelHub,
    CloseCode,
    Connection,
    ConnectionPorts,
    FrameSocket,
    SocketConnection,
)
from backgammon_server.api.cursors import checked_cursor, decode_cursor, encode_cursor
from backgammon_server.api.errors import (
    BEARER_CHALLENGE,
    CROSS_SITE,
    INTERNAL_ERROR_MESSAGE,
    NO_SESSION,
    TOO_MANY_REQUESTS,
    Refusal,
    add_error_handlers,
    code_for_status,
    documented_refusal,
    refusal_for,
    retry_after_seconds,
)
from backgammon_server.api.feed import REPLAY_LIMIT, MatchFeed
from backgammon_server.api.health import (
    DATABASE_TIMEOUT,
    DatabaseProbe,
    health_router,
)
from backgammon_server.api.history import history_router
from backgammon_server.api.identity import identity_router
from backgammon_server.api.limits import UNKNOWN_CLIENT, admit, client_key
from backgammon_server.api.matches import matches_router
from backgammon_server.api.metrics import METRICS_PATH, metrics_router
from backgammon_server.api.origins import (
    MAX_LOGGED_ORIGIN,
    UNSAFE_METHODS,
    OriginCheck,
    admits_origin,
    origin_dependency,
)
from backgammon_server.api.paths import (
    API_PREFIX,
    BOT_CHANNEL_PATH,
    BOT_PREFIX,
    DOCS_URL,
    GUEST_SESSIONS_PATH,
    MATCH_CHANNEL_PATH,
    OPENAPI_URL,
    bot_match_path,
    match_channel_path,
    match_path,
)
from backgammon_server.api.renewal import SessionRenewal
from backgammon_server.api.request_log import (
    ERROR_CODE_STATE_KEY,
    QUIET_ROUTES,
    REQUEST_ID_HEADER,
    IdFactory,
    RequestLog,
    accepted_request_id,
    sequential_ids,
)
from backgammon_server.api.sessions import (
    GRANT_STATE_KEY,
    SESSION_COOKIE_NAME,
    SESSION_SCHEME,
    OptionalPrincipalDependency,
    PrincipalDependency,
    SessionCookie,
    authenticate,
    identify,
    optional_principal_dependency,
    principal_dependency,
    renew_session,
)
from backgammon_server.api.spa import (
    ASSETS_DIRECTORY,
    INDEX,
    SinglePageApp,
    mount_single_page_app,
)
from backgammon_server.api.views import (
    HOT_SEAT,
    JSON_MEDIA_TYPE,
    LEGACY_RANDOM,
    MATCH_RESULTS,
    USER_KINDS,
    analysis_view,
    bot_decision_view,
    bot_match_detail_view,
    bot_match_line_view,
    bot_matches_view,
    bot_new_match,
    catalogue_view,
    commentary_views,
    exhibition_view,
    exhibitions_view,
    history_view,
    new_exhibition,
    new_match,
    replay_view,
    snapshot_view,
    summary_view,
    user_view,
    wire_response,
)

__all__ = [
    "ABNORMAL_CLOSE",
    "API_PREFIX",
    "API_TITLE",
    "ASSETS_DIRECTORY",
    "BEARER_CHALLENGE",
    "BOT_CHANNEL_PATH",
    "BOT_PREFIX",
    "BOT_SCHEME",
    "CROSS_SITE",
    "DATABASE_TIMEOUT",
    "DOCS_URL",
    "ERROR_CODE_STATE_KEY",
    "GRANT_STATE_KEY",
    "GUEST_SESSIONS_PATH",
    "HOT_SEAT",
    "INDEX",
    "INTERNAL_ERROR_MESSAGE",
    "JSON_MEDIA_TYPE",
    "LEGACY_RANDOM",
    "MATCH_CHANNEL_PATH",
    "MATCH_RESULTS",
    "MAX_FRAME_SIZE",
    "MAX_LOGGED_ORIGIN",
    "MAX_WAIT",
    "MAX_WATCHERS_PER_CLIENT",
    "MAX_WATCHERS_PER_MATCH",
    "METRICS_PATH",
    "NO_SESSION",
    "OPENAPI_URL",
    "QUIET_ROUTES",
    "REFUSED_BOT_REASON",
    "REPLAY_LIMIT",
    "REQUEST_ID_HEADER",
    "SEND_QUEUE_LIMIT",
    "SESSION_COOKIE_NAME",
    "SESSION_SCHEME",
    "TOKEN_CHECK_INTERVAL",
    "TOO_MANY_REQUESTS",
    "UNKNOWN_CLIENT",
    "UNSAFE_METHODS",
    "USER_KINDS",
    "ArenaUseCases",
    "BotChannels",
    "BotConnection",
    "BotConnectionPorts",
    "BotFeed",
    "BotUseCases",
    "ChannelHub",
    "ChannelUseCases",
    "CloseCode",
    "Connection",
    "ConnectionPorts",
    "DatabaseProbe",
    "DecisionSubscriber",
    "FrameSocket",
    "IdFactory",
    "MatchChannels",
    "MatchFeed",
    "OptionalPrincipalDependency",
    "OriginCheck",
    "PrincipalDependency",
    "Refusal",
    "RequestLog",
    "RestUseCases",
    "SessionCookie",
    "SessionRenewal",
    "SinglePageApp",
    "SocketConnection",
    "accepted_request_id",
    "ack_message",
    "add_error_handlers",
    "admit",
    "admits_origin",
    "analysis_view",
    "arena_router",
    "authenticate",
    "authenticate_bot",
    "bearer_secret",
    "bot_ack_message",
    "bot_decision_view",
    "bot_dependency",
    "bot_error_message",
    "bot_hello_first_message",
    "bot_match_detail_view",
    "bot_match_line_view",
    "bot_match_path",
    "bot_matches_view",
    "bot_new_match",
    "bot_router",
    "catalogue_router",
    "catalogue_view",
    "checked_cursor",
    "client_key",
    "code_for_status",
    "commentary_views",
    "count_call",
    "create_api",
    "decode_cursor",
    "documented_refusal",
    "encode_cursor",
    "error_message",
    "exhibition_view",
    "exhibitions_view",
    "health_router",
    "hello_first_message",
    "history_router",
    "history_view",
    "identify",
    "identity_router",
    "invalid_frame_message",
    "match_channel_path",
    "match_channel_router",
    "match_path",
    "matches_router",
    "metrics_router",
    "mount_single_page_app",
    "new_exhibition",
    "new_match",
    "optional_principal_dependency",
    "origin_dependency",
    "presence_of",
    "principal_dependency",
    "read_command_as_json",
    "refusal_for",
    "renew_session",
    "replay_view",
    "retry_after_seconds",
    "sequential_ids",
    "snapshot_view",
    "summary_view",
    "turn_command",
    "unsupported_version_message",
    "user_view",
    "watcher_command_message",
    "welcome_message",
    "wire_response",
]
