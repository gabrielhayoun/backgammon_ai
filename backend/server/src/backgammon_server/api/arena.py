"""The arena: start an exhibition between two bots, and list them (BG-67, ADR-017).

- ``POST /api/v1/arena/matches`` takes a ``StartExhibitionRequest`` and answers 201 with
  the new exhibition's ``ExhibitionSummary``, whose ``Location`` is the match; the match
  plays itself, paced, and anyone with a session watches it on its socket
  (``/ws/matches/{match_id}``) and reads its snapshot and replay;
- ``GET /api/v1/arena/matches`` answers ``Exhibitions``: the live and the recent ones,
  newest first, ``limit`` of them (default 20, at most 50).

The use cases decide who may do this and how many exhibitions may play: a person with
the player role starts one, and the arena's limits and the operator's guards for paid
models refuse a start with 409. The routes map the request and the result. Starting one
needs an allowed ``Origin`` and counts against the guest's hourly limit of exhibitions.
"""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from backgammon_protocol import (
    MAX_EXHIBITIONS_PAGE,
    Exhibitions,
    ExhibitionSummary,
    StartExhibitionRequest,
)
from backgammon_server.api.errors import (
    NO_SESSION,
    TOO_MANY_REQUESTS,
    documented_refusal,
)
from backgammon_server.api.limits import admit
from backgammon_server.api.origins import OriginCheck
from backgammon_server.api.paths import API_PREFIX, match_path
from backgammon_server.api.sessions import PrincipalDependency
from backgammon_server.api.views import (
    exhibition_view,
    exhibitions_view,
    new_exhibition,
    wire_response,
)
from backgammon_server.application import (
    DEFAULT_EXHIBITION_LIMIT,
    ListExhibitions,
    Principal,
    RateLimiter,
    StartExhibition,
)

__all__ = ["arena_router"]


def arena_router(
    start_exhibition: StartExhibition,
    list_exhibitions: ListExhibitions,
    *,
    exhibition_starts: RateLimiter,
    current_principal: PrincipalDependency,
    origin_check: OriginCheck,
) -> APIRouter:
    """Build the router of the arena.

    :param start_exhibition: Starts an exhibition.
    :param list_exhibitions: Lists the exhibitions.
    :param exhibition_starts: Counts the exhibitions each guest starts.
    :param current_principal: The dependency that resolves the session cookie.
    :param origin_check: The dependency that refuses unsafe requests from other pages.
    """
    router = APIRouter(
        prefix=API_PREFIX,
        tags=["arena"],
        dependencies=[Depends(origin_check)],
        responses={HTTPStatus.TOO_MANY_REQUESTS: documented_refusal(TOO_MANY_REQUESTS)},
    )

    @router.post(
        "/arena/matches",
        operation_id="start_exhibition",
        status_code=HTTPStatus.CREATED,
        response_model=ExhibitionSummary,
        response_description="The new exhibition, between games, at `seq` 1.",
        summary="Start an exhibition between two bots",
        description=(
            "Starts a match between any two bots of the catalogue "
            "(`GET /api/v1/bots`), to a number of points or for money, and sets it "
            "going: the bots play by themselves, each decision taking at least the "
            "operator's pace, in the arena's own process pool. A bot with levels, such "
            "as Claude, plays at the difficulty its seat chooses, or at its default. "
            "Anyone with a session watches it on `/ws/matches/{match_id}` and reads "
            "its replay. A paid bot counts against the operator's daily money cap and "
            "kill switch, as in a match against it. The arena holds a few exhibitions "
            "at once, one for each guest, and fewer with a paid bot. `Location` names "
            "the match."
        ),
        responses={
            HTTPStatus.CREATED: {
                "headers": {
                    "Location": {
                        "description": "The path that loads the new match.",
                        "schema": {"type": "string"},
                    }
                }
            },
            HTTPStatus.UNAUTHORIZED: documented_refusal(NO_SESSION),
            HTTPStatus.FORBIDDEN: documented_refusal(
                "`FORBIDDEN`: the user may not start a match: it is a bot, or lacks "
                "the player role; or the request comes from a page whose `Origin` is "
                "not on the server's allowed origins (`BG_ALLOWED_ORIGINS`)."
            ),
            HTTPStatus.CONFLICT: documented_refusal(
                "`BOT_UNAVAILABLE`: a bot exists but cannot play now, such as Claude "
                "while the kill switch is on or the day's budget is spent; or "
                "`LIMIT_REACHED`: the arena is closed or full, the guest has an "
                "exhibition in progress, or the exhibitions with a paid bot are all "
                "playing."
            ),
            HTTPStatus.UNPROCESSABLE_CONTENT: documented_refusal(
                "`INVALID_MESSAGE`: the body is not a valid `StartExhibitionRequest`; "
                "or `NOT_FOUND`: a side is no bot of the catalogue."
            ),
        },
    )
    async def start_new_exhibition(
        request: StartExhibitionRequest,
        principal: Annotated[Principal, Depends(current_principal)],
    ) -> Response:
        """Start the exhibition the request asks for."""
        admit(exhibition_starts, principal.user_id, what="exhibitions started")
        exhibition = await start_exhibition.execute(principal, new_exhibition(request))
        return wire_response(
            exhibition_view(exhibition),
            status_code=HTTPStatus.CREATED,
            headers={"Location": match_path(exhibition.entry.match_id)},
        )

    @router.get(
        "/arena/matches",
        operation_id="list_exhibitions",
        response_model=Exhibitions,
        response_description="The live and the recent exhibitions, newest first.",
        summary="List the exhibitions",
        description=(
            "Lists the exhibitions, the ones being played and the finished ones, "
            "newest first, each with its two bots, the difficulty of each seat, its "
            "format, its score, its status and whether a paid bot plays. The "
            "`match_id` is the match's socket, `/ws/matches/{match_id}`, while it is "
            "played, and its replay, `GET /api/v1/matches/{match_id}/replay`, "
            "afterwards."
        ),
        responses={
            HTTPStatus.UNAUTHORIZED: documented_refusal(NO_SESSION),
            HTTPStatus.UNPROCESSABLE_CONTENT: documented_refusal(
                "`INVALID_MESSAGE`: `limit` is out of range."
            ),
        },
    )
    async def list_all_exhibitions(
        principal: Annotated[Principal, Depends(current_principal)],
        limit: Annotated[
            int,
            Query(
                ge=1,
                le=MAX_EXHIBITIONS_PAGE,
                description="How many exhibitions the list holds.",
            ),
        ] = DEFAULT_EXHIBITION_LIMIT,
    ) -> Response:
        """List the newest exhibitions."""
        del principal  # an exhibition is public: the session only counts the call
        return wire_response(
            exhibitions_view(await list_exhibitions.execute(limit=limit))
        )

    return router
