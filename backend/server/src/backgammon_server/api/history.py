"""A guest's history and the replay of a match: the matches' read side (FR-207).

- ``GET /api/v1/me/matches`` answers the principal's own matches, newest first, as a
  ``MatchHistory``: ``limit`` of them (default 20, at most 100) and the ``next_cursor``
  to send back as ``cursor`` for the next, older page.
- ``GET /api/v1/matches/{match_id}/replay`` answers a ``MatchReplay``: the match's
  events in ``seq`` order, each with the match view after it, ``limit`` frames (default
  250, at most 500) after the ``seq`` ``after``, and the ``next_after`` that asks for
  the next page. Each frame carries the TD network's ``analysis`` of the position it
  shows, or ``null`` (BG-64).

Only the principal's own matches are listed, and only a holder of a seat replays one
(ADR-010): the use cases decide, and the routes map the request and the result.
"""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response
from pydantic import AfterValidator

from backgammon_protocol import (
    IDENTIFIER_PATTERN,
    MAX_CURSOR_LENGTH,
    MAX_IDENTIFIER_LENGTH,
    MatchHistory,
    MatchReplay,
)
from backgammon_server.api.cursors import checked_cursor, decode_cursor
from backgammon_server.api.errors import (
    NO_SESSION,
    TOO_MANY_REQUESTS,
    documented_refusal,
)
from backgammon_server.api.origins import OriginCheck
from backgammon_server.api.paths import API_PREFIX
from backgammon_server.api.sessions import PrincipalDependency
from backgammon_server.api.views import history_view, replay_view, wire_response
from backgammon_server.application import (
    DEFAULT_PAGE_SIZE,
    DEFAULT_REPLAY_LIMIT,
    MAX_PAGE_SIZE,
    MAX_REPLAY_LIMIT,
    GetMatchReplay,
    ListMyMatches,
    MatchId,
    Principal,
)

__all__ = ["history_router"]


def history_router(
    list_my_matches: ListMyMatches,
    get_match_replay: GetMatchReplay,
    *,
    current_principal: PrincipalDependency,
    origin_check: OriginCheck,
) -> APIRouter:
    """Build the router of the history and the replays.

    :param list_my_matches: Lists the principal's matches.
    :param get_match_replay: Reads a page of a match's replay.
    :param current_principal: The dependency that resolves the session cookie.
    :param origin_check: The dependency that refuses unsafe requests from other pages.
    """
    router = APIRouter(
        prefix=API_PREFIX,
        tags=["history"],
        dependencies=[Depends(origin_check)],
        responses={HTTPStatus.TOO_MANY_REQUESTS: documented_refusal(TOO_MANY_REQUESTS)},
    )

    @router.get(
        "/me/matches",
        operation_id="list_my_matches",
        response_model=MatchHistory,
        response_description="A page of the user's matches, newest first.",
        summary="List my matches",
        description=(
            "Lists the matches where the user holds a seat, newest first, with the "
            "opponent, the format, the score, the status and the result from the "
            "user's side. A hot-seat match has no opponent and no result; its "
            "`winner` says which side won. The history belongs to the browser's "
            "session: another browser, or a cleared cookie, starts an empty one. "
            "Send `next_cursor` back as `cursor` for the next page."
        ),
        responses={
            HTTPStatus.UNAUTHORIZED: documented_refusal(NO_SESSION),
            HTTPStatus.UNPROCESSABLE_CONTENT: documented_refusal(
                "`INVALID_MESSAGE`: `limit` is out of range, or `cursor` is not a "
                "`next_cursor` this API gave."
            ),
        },
    )
    async def list_matches(
        principal: Annotated[Principal, Depends(current_principal)],
        limit: Annotated[
            int,
            Query(
                ge=1,
                le=MAX_PAGE_SIZE,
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
        """List a page of the principal's matches."""
        page = await list_my_matches.execute(
            principal,
            limit=limit,
            after=None if cursor is None else decode_cursor(cursor),
        )
        return wire_response(history_view(page))

    @router.get(
        "/matches/{match_id}/replay",
        operation_id="replay_match",
        response_model=MatchReplay,
        response_description="A page of the match's events and the match after each.",
        summary="Replay a match",
        description=(
            "Returns the match's events in `seq` order, each with the match view "
            "after it, so that a viewer shows any moment without computing one. The "
            "first frame is `match_created`; a match in progress returns the events "
            "it has so far. A page holds `limit` frames after the `seq` `after`; "
            "`next_after`, when it is not null, is the `after` of the next page. "
            "Each frame carries `analysis`: the TD network's cubeless chances for "
            "both sides in the position the frame shows (the board of the game "
            "with the side on turn about to roll), the exact result for the end "
            "of a game, and null when the frame shows no position or the server "
            "has no network."
        ),
        responses={
            HTTPStatus.UNAUTHORIZED: documented_refusal(NO_SESSION),
            HTTPStatus.FORBIDDEN: documented_refusal(
                "`FORBIDDEN`: the user holds no seat in the match; no role reads "
                "another guest's match."
            ),
            HTTPStatus.NOT_FOUND: documented_refusal(
                "`NOT_FOUND`: no match has this id."
            ),
            HTTPStatus.UNPROCESSABLE_CONTENT: documented_refusal(
                "`INVALID_MESSAGE`: the match id is not a valid identifier, or "
                "`after` or `limit` is out of range."
            ),
        },
    )
    async def replay_match(
        match_id: Annotated[
            str,
            Path(
                pattern=IDENTIFIER_PATTERN,
                min_length=1,
                max_length=MAX_IDENTIFIER_LENGTH,
                description="The match's id.",
            ),
        ],
        principal: Annotated[Principal, Depends(current_principal)],
        after: Annotated[
            int,
            Query(
                ge=0,
                description="The `seq` of the last frame the client has; 0 to start.",
            ),
        ] = 0,
        limit: Annotated[
            int,
            Query(
                ge=1,
                le=MAX_REPLAY_LIMIT,
                description="How many frames the page holds.",
            ),
        ] = DEFAULT_REPLAY_LIMIT,
    ) -> Response:
        """Return a page of the match's replay."""
        replay = await get_match_replay.execute(
            principal, MatchId(match_id), after=after, limit=limit
        )
        return wire_response(replay_view(replay))

    return router
