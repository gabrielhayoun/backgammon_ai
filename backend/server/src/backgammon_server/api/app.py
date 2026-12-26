"""The API's application: :func:`create_api` builds it over the wired use cases.

The API is built by hand from what the composition root gives it (Y103): the use cases
it calls, the limits on the cookie routes, the origins whose pages may change something,
how to write the session cookie, the bot that ``random`` names, the catalogue of
built-in bots, the live channels of the
matches, whose WebSocket route it serves when it is given them, the Bot API's channels,
whose routes and socket it serves when it is given them (BG-50), and the probe of the
database that the health check asks, when there is a database.
There is no module-level app and no global state, so every test builds its own over
in-memory adapters, and :func:`backgammon_server.main.create_app` builds the real one.
"""

from collections.abc import Callable, Iterable
from contextlib import AbstractAsyncContextManager
from typing import Final, Protocol

from fastapi import FastAPI
from starlette.types import ASGIApp

from backgammon_server import __version__
from backgammon_server.api.arena import arena_router
from backgammon_server.api.bot_channels import BotChannels
from backgammon_server.api.bots import bot_router
from backgammon_server.api.catalogue import catalogue_router
from backgammon_server.api.channels import MatchChannels, match_channel_router
from backgammon_server.api.errors import add_error_handlers
from backgammon_server.api.health import DatabaseProbe, health_router
from backgammon_server.api.history import history_router
from backgammon_server.api.identity import identity_router
from backgammon_server.api.matches import matches_router
from backgammon_server.api.metrics import metrics_router
from backgammon_server.api.origins import origin_dependency
from backgammon_server.api.paths import DOCS_URL, OPENAPI_URL
from backgammon_server.api.renewal import SessionRenewal
from backgammon_server.api.request_log import IdFactory, RequestLog, sequential_ids
from backgammon_server.api.sessions import (
    SessionCookie,
    optional_principal_dependency,
    principal_dependency,
)
from backgammon_server.application import (
    CreateGuest,
    GetMatchReplay,
    GetMatchSnapshot,
    ListBotCatalogue,
    ListExhibitions,
    ListMyMatches,
    RateLimiter,
    ResolvePrincipal,
    StartExhibition,
    StartMatch,
    UserId,
)
from backgammon_server.application.metrics import (
    NO_METRICS,
    Metrics,
    MetricsExposition,
)

__all__ = ["API_TITLE", "ArenaUseCases", "RestUseCases", "create_api"]

API_TITLE: Final = "Backgammon AI"
"""The title of the OpenAPI document."""

_DESCRIPTION: Final = (
    "The REST API of the backgammon platform: guest sessions, starting a match, "
    "loading it, a guest's own history and the replay of a match, and the Bot API of "
    "outside bots. Live play goes through the WebSocket channels.\n\n"
    "A browser authenticates with the `bg_session` cookie that "
    "`POST /api/v1/guest-sessions` sets; an outside bot with the Bearer token the "
    "operator issued, under `/api/v1/bot`. Every refusal is an `ErrorResponse` whose "
    "`code` is stable."
)

_TAGS: Final = (
    {"name": "health", "description": "Whether the server is up."},
    {"name": "sessions", "description": "Guest sessions and the current user."},
    {
        "name": "catalogue",
        "description": "The built-in bots a match can be played against.",
    },
    {"name": "matches", "description": "Starting a match, and loading it."},
    {
        "name": "history",
        "description": "A guest's own matches, and the replay of each.",
    },
)

_ARENA_TAG: Final = {
    "name": "arena",
    "description": "Exhibitions between two bots, which anyone watches and replays.",
}

_BOT_TAG: Final = {
    "name": "bots",
    "description": (
        "The Bot API: outside bots, with a Bearer token the operator issued, wait for "
        "their decisions, send commands and start matches against built-in bots."
    ),
}


class _ObservedApi(FastAPI):
    """The API's app, with the request log outside Starlette's error middleware.

    ``add_middleware`` puts a middleware inside the error middleware, which sends the
    500 of an unhandled exception and raises it again: only a layer around it sees that
    answer, and logs the exception once (:class:`~backgammon_server.api.request_log.
    RequestLog`, BG-73).
    """

    correlation_ids: IdFactory
    """Makes the ids of requests and connections; set by :func:`create_api`."""

    metrics: Metrics
    """Counts and times the requests; set by :func:`create_api`."""

    def build_middleware_stack(self) -> ASGIApp:
        """Build the stack, and wrap it in the request log."""
        return RequestLog(
            super().build_middleware_stack(),
            new_id=self.correlation_ids,
            metrics=self.metrics,
        )


class RestUseCases(Protocol):
    """The use cases the REST API calls.

    The composition root's ``Application`` has them, and so does any test harness that
    wires them.
    """

    @property
    def create_guest(self) -> CreateGuest:
        """Creates a guest and its session."""

    @property
    def resolve_principal(self) -> ResolvePrincipal:
        """Turns a session id into a principal, and slides the session."""

    @property
    def guest_creations(self) -> RateLimiter:
        """Counts the guests each client address creates."""

    @property
    def session_calls(self) -> RateLimiter:
        """Counts the cookie calls each guest makes."""

    @property
    def match_starts(self) -> RateLimiter:
        """Counts the matches each guest starts."""

    @property
    def list_bot_catalogue(self) -> ListBotCatalogue:
        """Lists the built-in bots in order of strength."""

    @property
    def start_match(self) -> StartMatch:
        """Starts a match against a bot or in hot-seat."""

    @property
    def get_match_snapshot(self) -> GetMatchSnapshot:
        """Reads a match."""

    @property
    def list_my_matches(self) -> ListMyMatches:
        """Lists the principal's own matches."""

    @property
    def get_match_replay(self) -> GetMatchReplay:
        """Reads a page of a match's replay."""


class ArenaUseCases(Protocol):
    """The use cases of the arena's routes (BG-67): a server serves them or not.

    The composition root's ``Application`` has them, and so does any test rig that
    wires them.
    """

    @property
    def start_exhibition(self) -> StartExhibition:
        """Starts an exhibition between two bots."""

    @property
    def list_exhibitions(self) -> ListExhibitions:
        """Lists the exhibitions."""

    @property
    def exhibition_starts(self) -> RateLimiter:
        """Counts the exhibitions each guest starts."""


def create_api(  # noqa: PLR0913 (the composition root's parts, all keyword-only)
    use_cases: RestUseCases,
    *,
    session_cookie: SessionCookie,
    random_bot_id: UserId,
    allowed_origins: Iterable[str] = (),
    channels: MatchChannels | None = None,
    bots: BotChannels | None = None,
    arena: ArenaUseCases | None = None,
    lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]] | None = None,
    database_probe: DatabaseProbe | None = None,
    correlation_ids: IdFactory | None = None,
    metrics: Metrics = NO_METRICS,
    exposition: MetricsExposition | None = None,
    metrics_token: str | None = None,
) -> FastAPI:
    """Build the API over the use cases: REST, the live channels, and the Bot API.

    :param use_cases: The wired use cases.
    :param session_cookie: Writes the session cookie, Secure or not.
    :param random_bot_id: The user of the bot that a request's ``random`` opponent
        names: the built-in Random bot.
    :param allowed_origins: The origins whose pages may change something with a guest's
        cookie, in canonical form (the settings' ``BG_ALLOWED_ORIGINS``): an unsafe
        request of the cookie routes from any other page is refused with 403. None by
        default, which refuses every page that names its origin; a request without an
        ``Origin`` is not a browser's and goes on.
    :param channels: The live channels of the matches, if the app serves them: their
        WebSocket route is ``/ws/matches/{match_id}``, outside the OpenAPI document.
    :param bots: The Bot API's channels, if the app serves the Bot API: its routes
        under ``/api/v1/bot``, with the ``BotToken`` scheme, and its socket
        ``/ws/bot``, outside the OpenAPI document (BG-50).
    :param arena: The arena's use cases, if the app serves its routes under
        ``/api/v1/arena`` (BG-67).
    :param lifespan: What runs when the server starts and stops, if anything: the
        composition root starts the application there, and closes the channels and
        shuts the application down.
    :param database_probe: Tells whether the database answers, for the health check;
        none when the server keeps its data in memory.
    :param correlation_ids: Makes the ids of requests and socket connections for the
        logs (BG-73); counting ids by default, the composition root gives random ones.
    :param metrics: Counts and times each request (BG-74); nothing by default.
    :param exposition: Serves the metrics at ``GET /metrics``, outside the API's prefix
        and the OpenAPI document; without it the route does not exist (BG-74).
    :param metrics_token: The Bearer token ``/metrics`` asks for; none lets anyone read,
        which the settings allow in development only.
    :return: The app; its OpenAPI document is at ``/api/v1/openapi.json`` and its
        browsable documentation at ``/api/v1/docs``.
    """
    tags = [*_TAGS]
    if arena is not None:
        tags.append(_ARENA_TAG)
    if bots is not None:
        tags.append(_BOT_TAG)
    app = _ObservedApi(
        title=API_TITLE,
        version=__version__,
        description=_DESCRIPTION,
        openapi_url=OPENAPI_URL,
        openapi_tags=tags,
        docs_url=DOCS_URL,
        redoc_url=None,
        swagger_ui_oauth2_redirect_url=None,
        separate_input_output_schemas=False,
        lifespan=lifespan,
    )
    app.correlation_ids = (
        sequential_ids() if correlation_ids is None else correlation_ids
    )
    app.metrics = metrics
    add_error_handlers(app)
    app.add_middleware(SessionRenewal, cookie=session_cookie)
    origin_check = origin_dependency(allowed_origins)
    current_principal = principal_dependency(
        use_cases.resolve_principal, use_cases.session_calls
    )
    app.include_router(health_router(database_probe))
    app.include_router(
        identity_router(
            use_cases.create_guest,
            session_cookie,
            guest_creations=use_cases.guest_creations,
            current_principal=current_principal,
            current_principal_if_any=optional_principal_dependency(
                use_cases.resolve_principal, use_cases.session_calls
            ),
            origin_check=origin_check,
        )
    )
    app.include_router(catalogue_router(use_cases.list_bot_catalogue))
    app.include_router(
        matches_router(
            use_cases.start_match,
            use_cases.get_match_snapshot,
            random_bot_id,
            match_starts=use_cases.match_starts,
            current_principal=current_principal,
            origin_check=origin_check,
        )
    )
    app.include_router(
        history_router(
            use_cases.list_my_matches,
            use_cases.get_match_replay,
            current_principal=current_principal,
            origin_check=origin_check,
        )
    )
    if arena is not None:
        app.include_router(
            arena_router(
                arena.start_exhibition,
                arena.list_exhibitions,
                exhibition_starts=arena.exhibition_starts,
                current_principal=current_principal,
                origin_check=origin_check,
            )
        )
    if exposition is not None:
        app.include_router(metrics_router(exposition, token=metrics_token))
    if channels is not None:
        app.include_router(match_channel_router(channels))
    if bots is not None:
        app.include_router(bot_router(bots))
    return app
