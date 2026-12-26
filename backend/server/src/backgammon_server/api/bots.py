"""The Bot API's routes: outside bots play with a Bearer token (BG-50, ADR-005).

Every route takes the token the operator issued, in ``Authorization: Bearer``, and
nothing else (:mod:`~backgammon_server.api.bearer`); every call counts against the
token's rate. The routes map requests and results, and the use cases decide:

- ``GET /api/v1/bot/me``: the bot behind the token, so that a client checks its token;
- ``GET /api/v1/bot/decisions?wait=N``: the decisions the bot's seats owe, waiting up to
  N seconds (at most :data:`MAX_WAIT`) for one, through the
  :class:`~backgammon_server.api.bot_feed.BotFeed`; a client that goes away ends its
  poll at once;
- ``POST /api/v1/bot/matches/{match_id}/commands``: one of the browser's game commands,
  through the match's session, answered with the ``ack`` or a refusal;
- ``POST /api/v1/bot/matches``: a match against a built-in bot, and
  ``GET /api/v1/bot/matches/{match_id}``: the match as it stands;
- ``GET /api/v1/bot/matches``: the bot's own matches, newest first, page by page, and
  ``GET /api/v1/bot/matches/{match_id}/detail``: one of them with the decision the bot
  owes and the result (BG-60);
- ``/ws/bot``: the bot's socket (:class:`~backgammon_server.api.bot_channels.
  BotChannels`), outside the OpenAPI document like the match socket.
"""

import asyncio
import json
from collections.abc import Coroutine
from http import HTTPStatus
from typing import Annotated, Final

from fastapi import (
    APIRouter,
    Body,
    Depends,
    Path,
    Query,
    Request,
    Response,
    WebSocket,
)
from pydantic import (
    AfterValidator,
    TypeAdapter,
    ValidatorFunctionWrapHandler,
    WrapValidator,
)
from starlette.types import Receive

from backgammon_protocol import (
    IDENTIFIER_PATTERN,
    MAX_CURSOR_LENGTH,
    MAX_HISTORY_PAGE,
    MAX_IDENTIFIER_LENGTH,
    BotAckMessage,
    BotDecisions,
    BotMatchDetail,
    BotMatches,
    BotMatchRequest,
    CommandMessage,
    MatchSnapshot,
    UserView,
)
from backgammon_server.api.bearer import bot_dependency
from backgammon_server.api.bot_channels import BotChannels
from backgammon_server.api.commands import bot_ack_message, turn_command
from backgammon_server.api.cursors import checked_cursor, decode_cursor
from backgammon_server.api.errors import documented_refusal, refusal_for
from backgammon_server.api.paths import BOT_CHANNEL_PATH, BOT_PREFIX, bot_match_path
from backgammon_server.api.views import (
    bot_decision_view,
    bot_match_detail_view,
    bot_matches_view,
    bot_new_match,
    snapshot_view,
    user_view,
    wire_response,
)
from backgammon_server.application import (
    DEFAULT_PAGE_SIZE,
    AuthenticatedBot,
    MatchId,
    PendingDecision,
)

__all__ = ["MAX_WAIT", "bot_router", "read_command_as_json"]

MAX_WAIT: Final = 30
"""The longest a poll waits, in seconds (ADR-005)."""

_COMMANDS: Final = TypeAdapter[CommandMessage](CommandMessage)

_UNAUTHENTICATED: Final = (
    "`NOT_AUTHENTICATED`: no bot token, or a malformed, unknown or revoked one; "
    "`WWW-Authenticate: Bearer`."
)
_TOO_MANY: Final = (
    "`LIMIT_REACHED`: the token made all the calls its rate allows lately; "
    "`Retry-After` says when to call again."
)
_MATCH_ID: Final = Path(
    pattern=IDENTIFIER_PATTERN,
    min_length=1,
    max_length=MAX_IDENTIFIER_LENGTH,
    description="The match's id.",
)


def read_command_as_json(
    value: object, handler: ValidatorFunctionWrapHandler
) -> CommandMessage:
    """Read a command body as the JSON it was, with the protocol's strict models.

    FastAPI validates a body in Python mode, from the decoded JSON, where the strict
    ``CommandId`` refuses the text of a UUID; JSON mode reads it, as every socket frame
    is read. The schema stays ``CommandMessage``'s.

    :param value: The body, decoded from JSON.
    :param handler: Pydantic's own validation, which is not used.
    :raises ValidationError: If the body is not a valid command.
    """
    del handler
    return _COMMANDS.validate_json(json.dumps(value))


def bot_router(channels: BotChannels) -> APIRouter:
    """Build the router of the Bot API: its REST routes and its socket.

    :param channels: The bots' live side, with the use cases the routes call.
    """
    use_cases = channels.use_cases
    rest = APIRouter(prefix=BOT_PREFIX, tags=["bots"])
    current_bot = bot_dependency(use_cases.verify_bot_token, use_cases.bot_calls)

    @rest.get(
        "/me",
        operation_id="read_bot",
        response_model=UserView,
        response_description="The bot behind the token.",
        summary="Read the bot behind a token",
        description="Returns the bot user the token stands for, to check a token.",
        responses={
            HTTPStatus.UNAUTHORIZED: documented_refusal(_UNAUTHENTICATED),
            HTTPStatus.TOO_MANY_REQUESTS: documented_refusal(_TOO_MANY),
        },
    )
    async def read_bot(
        caller: Annotated[AuthenticatedBot, Depends(current_bot)],
    ) -> Response:
        """Return the bot behind the request's token."""
        return wire_response(user_view(caller.principal))

    @rest.get(
        "/decisions",
        operation_id="wait_for_decisions",
        response_model=BotDecisions,
        response_description="The decisions the bot owes; none when the wait ran out.",
        summary="Wait for the decisions the bot owes",
        description=(
            "Returns every decision the bot's seats owe now, in all its matches, with "
            "the match view and, for a play, the numbered legal plays. When it owes "
            "none, waits up to `wait` seconds for one, then returns an empty list. A "
            "token may have one waiting poll at a time."
        ),
        responses={
            HTTPStatus.UNAUTHORIZED: documented_refusal(_UNAUTHENTICATED),
            HTTPStatus.UNPROCESSABLE_CONTENT: documented_refusal(
                "`INVALID_MESSAGE`: `wait` is not a whole number from 0 to 30."
            ),
            HTTPStatus.TOO_MANY_REQUESTS: documented_refusal(
                f"{_TOO_MANY} Also when another poll of the token is waiting."
            ),
        },
    )
    async def wait_for_decisions(
        request: Request,
        caller: Annotated[AuthenticatedBot, Depends(current_bot)],
        wait: Annotated[
            int,
            Query(
                ge=0,
                le=MAX_WAIT,
                description="Seconds to wait for a decision when none is owed now.",
            ),
        ] = 0,
    ) -> Response:
        """Return the decisions the bot owes, waiting for one when it owes none."""
        decisions = await _unless_disconnected(
            request.receive, channels.feed.wait(caller, seconds=wait)
        )
        return wire_response(
            BotDecisions(
                decisions=tuple(bot_decision_view(item) for item in decisions or ())
            )
        )

    @rest.post(
        "/matches",
        operation_id="start_bot_match",
        status_code=HTTPStatus.CREATED,
        response_model=MatchSnapshot,
        response_description="The new match, between games, at `seq` 1.",
        summary="Start a match against a built-in bot",
        description=(
            "Starts a match between the bot (White) and a built-in bot, such as "
            "`bot-random` or `bot-td-1ply`: any id that `GET /api/v1/bots` lists as "
            "available. The match is to a number of points or for money. The first "
            "game starts at once; `Location` names the match."
        ),
        responses={
            HTTPStatus.CREATED: {
                "headers": {
                    "Location": {
                        "description": "The path where the bot reads the match.",
                        "schema": {"type": "string"},
                    }
                }
            },
            HTTPStatus.UNAUTHORIZED: documented_refusal(_UNAUTHENTICATED),
            HTTPStatus.FORBIDDEN: documented_refusal(
                "`FORBIDDEN`: the token's bot may not play."
            ),
            HTTPStatus.CONFLICT: documented_refusal(
                "`LIMIT_REACHED`: the bot already plays as many matches as it may; or "
                "`BOT_UNAVAILABLE`: the built-in bot exists but cannot play now."
            ),
            HTTPStatus.UNPROCESSABLE_CONTENT: documented_refusal(
                "`INVALID_MESSAGE`: the body is not a valid `BotMatchRequest`; or "
                "`NOT_FOUND`: the opponent is not a built-in bot of the catalogue."
            ),
            HTTPStatus.TOO_MANY_REQUESTS: documented_refusal(_TOO_MANY),
        },
    )
    async def start_bot_match(
        body: BotMatchRequest, caller: Annotated[AuthenticatedBot, Depends(current_bot)]
    ) -> Response:
        """Start the match the bot asks for."""
        snapshot = await use_cases.start_bot_match.execute(
            caller.principal, bot_new_match(body)
        )
        return wire_response(
            snapshot_view(snapshot),
            status_code=HTTPStatus.CREATED,
            headers={"Location": bot_match_path(snapshot.match_id)},
        )

    @rest.get(
        "/matches",
        operation_id="list_bot_matches",
        response_model=BotMatches,
        response_description="A page of the bot's matches, newest first.",
        summary="List the bot's matches",
        description=(
            "Lists the matches where the bot holds a seat, in progress and finished, "
            "newest first: the ones it started and the ones the operator set up for "
            "it. Each line has the opponent, the format, the score, the status, "
            "whether the bot owes a decision now, and the result from the bot's side. "
            "Send `next_cursor` back as `cursor` for the next page."
        ),
        responses={
            HTTPStatus.UNAUTHORIZED: documented_refusal(_UNAUTHENTICATED),
            HTTPStatus.UNPROCESSABLE_CONTENT: documented_refusal(
                "`INVALID_MESSAGE`: `limit` is out of range, or `cursor` is not a "
                "`next_cursor` this API gave."
            ),
            HTTPStatus.TOO_MANY_REQUESTS: documented_refusal(_TOO_MANY),
        },
    )
    async def list_bot_matches(
        caller: Annotated[AuthenticatedBot, Depends(current_bot)],
        limit: Annotated[
            int,
            Query(
                ge=1,
                le=MAX_HISTORY_PAGE,
                description="How many matches the page lists.",
            ),
        ] = DEFAULT_PAGE_SIZE,
        cursor: Annotated[
            str | None,
            Query(
                min_length=1,
                max_length=MAX_CURSOR_LENGTH,
                description="The previous page's `next_cursor`; none for the first.",
            ),
            AfterValidator(checked_cursor),
        ] = None,
    ) -> Response:
        """List a page of the bot's own matches."""
        page = await use_cases.list_bot_matches.execute(
            caller.principal,
            limit=limit,
            after=None if cursor is None else decode_cursor(cursor),
        )
        return wire_response(bot_matches_view(page))

    @rest.get(
        "/matches/{match_id}/detail",
        operation_id="read_bot_match",
        response_model=BotMatchDetail,
        response_description="The match, with the decision the bot owes, if any.",
        summary="Read one of the bot's matches in detail",
        description=(
            "Returns one of the bot's matches as the bot sees it: its line (side, "
            "opponent, format, score, status and the result from the bot's side), the "
            "match view with its `seq`, and the decision the bot owes now, with the "
            "numbered legal plays for a play. The decision is current when read; a "
            "command that answers it later may meet `STALE_TURN`."
        ),
        responses={
            HTTPStatus.UNAUTHORIZED: documented_refusal(_UNAUTHENTICATED),
            HTTPStatus.NOT_FOUND: documented_refusal(
                "`NOT_FOUND`: no match has this id, or the bot holds no seat in it: "
                "the answer is the same, so it never tells whether a match exists."
            ),
            HTTPStatus.UNPROCESSABLE_CONTENT: documented_refusal(
                "`INVALID_MESSAGE`: the match id is not a valid identifier."
            ),
            HTTPStatus.TOO_MANY_REQUESTS: documented_refusal(_TOO_MANY),
        },
    )
    async def read_bot_match(
        match_id: Annotated[str, _MATCH_ID],
        caller: Annotated[AuthenticatedBot, Depends(current_bot)],
    ) -> Response:
        """Return one of the bot's matches with the decision it owes."""
        report = await use_cases.get_bot_match.execute(
            caller.principal, MatchId(match_id)
        )
        return wire_response(bot_match_detail_view(report))

    @rest.get(
        "/matches/{match_id}",
        operation_id="load_bot_match",
        response_model=MatchSnapshot,
        response_description="The match as it stands.",
        summary="Load one of the bot's matches",
        description=(
            "Returns one of the bot's matches as it stands; its phase says when it is "
            "over, after which no decision comes."
        ),
        responses={
            HTTPStatus.UNAUTHORIZED: documented_refusal(_UNAUTHENTICATED),
            HTTPStatus.FORBIDDEN: documented_refusal(
                "`FORBIDDEN`: the bot holds no seat in the match."
            ),
            HTTPStatus.NOT_FOUND: documented_refusal(
                "`NOT_FOUND`: no match has this id."
            ),
            HTTPStatus.UNPROCESSABLE_CONTENT: documented_refusal(
                "`INVALID_MESSAGE`: the match id is not a valid identifier."
            ),
            HTTPStatus.TOO_MANY_REQUESTS: documented_refusal(_TOO_MANY),
        },
    )
    async def load_bot_match(
        match_id: Annotated[str, _MATCH_ID],
        caller: Annotated[AuthenticatedBot, Depends(current_bot)],
    ) -> Response:
        """Return the match as it stands."""
        snapshot = await use_cases.get_match_snapshot.execute(
            caller.principal, MatchId(match_id)
        )
        return wire_response(snapshot_view(snapshot))

    @rest.post(
        "/matches/{match_id}/commands",
        operation_id="send_bot_command",
        response_model=BotAckMessage,
        response_description=(
            "The command was applied, or had been applied already (`duplicate`)."
        ),
        summary="Send a command for one of the bot's matches",
        description=(
            "Sends one of the browser's game commands, with its `cmd_id` and the "
            "`turn_id` of the decision it answers, through the match's session. A "
            "`cmd_id` sent again gets the same `ack`, marked as a duplicate."
        ),
        responses={
            HTTPStatus.UNAUTHORIZED: documented_refusal(_UNAUTHENTICATED),
            HTTPStatus.FORBIDDEN: documented_refusal(
                "`FORBIDDEN`: the bot holds no seat in the match."
            ),
            HTTPStatus.NOT_FOUND: documented_refusal(
                "`NOT_FOUND`: no match has this id."
            ),
            HTTPStatus.CONFLICT: documented_refusal(
                "`STALE_TURN`: the decision has passed; or `WRONG_PHASE`, "
                "`WRONG_SIDE`, `CUBE_UNAVAILABLE`: the rules refuse the command."
            ),
            HTTPStatus.UNPROCESSABLE_CONTENT: documented_refusal(
                "`INVALID_MESSAGE`: the body is not a valid `CommandMessage`, or the "
                "match id no identifier; or `UNKNOWN_PLAY`: no legal play has the id."
            ),
            HTTPStatus.TOO_MANY_REQUESTS: documented_refusal(_TOO_MANY),
            HTTPStatus.SERVICE_UNAVAILABLE: documented_refusal(
                "`INTERNAL_ERROR`: the server is stopping; send the command again, "
                "with the same `cmd_id`."
            ),
        },
    )
    async def send_bot_command(
        match_id: Annotated[str, _MATCH_ID],
        command: Annotated[CommandMessage, Body(), WrapValidator(read_command_as_json)],
        caller: Annotated[AuthenticatedBot, Depends(current_bot)],
    ) -> Response:
        """Send the command through its match's session, and answer its ``ack``."""
        match = MatchId(match_id)
        try:
            outcome = await use_cases.match_sessions.submit(
                caller.principal, turn_command(match, command)
            )
        except Exception as error:  # counted here, answered by the error handlers
            channels.metrics.command_refused(refusal_for(error).error.code)
            raise
        return wire_response(bot_ack_message(match, command.cmd_id, outcome))

    router = APIRouter()
    router.include_router(rest)

    @router.websocket(BOT_CHANNEL_PATH, name="bot_channel")
    async def bot_channel(websocket: WebSocket) -> None:
        """Serve a bot's socket to all its matches."""
        await channels.serve(websocket)

    return router


async def _unless_disconnected(
    receive: Receive,
    poll: Coroutine[object, object, tuple[PendingDecision, ...]],
) -> tuple[PendingDecision, ...] | None:
    """Run ``poll``, unless its client goes away first; leave no task behind.

    :param receive: The request's ASGI ``receive``, which says when the client leaves.
    :param poll: The waiting poll.
    :return: The poll's answer; ``None`` when the client left first.
    :raises ApplicationError: As the poll does.
    """
    answer = asyncio.create_task(poll)
    gone = asyncio.create_task(_disconnected(receive))
    try:
        await asyncio.wait((answer, gone), return_when=asyncio.FIRST_COMPLETED)
    finally:
        answer.cancel()
        gone.cancel()
        await asyncio.wait((answer, gone))
    if answer.cancelled():
        return None
    return answer.result()


async def _disconnected(receive: Receive) -> None:
    """Return once the client has gone away: ASGI's ``http.disconnect``."""
    while (await receive())["type"] != "http.disconnect":
        pass
