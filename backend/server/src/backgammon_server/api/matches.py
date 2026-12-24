"""Matches: start one against the Random bot or in hot-seat, and load it (FR-110).

- ``POST /api/v1/matches`` takes a ``CreateMatchRequest`` and answers 201 with the new
  match's ``MatchSnapshot``, whose ``Location`` names it. The match starts between
  games, at ``seq`` 1: its first game starts with a ``ready`` command on the match's
  socket (BG-24).
- ``GET /api/v1/matches/{match_id}`` answers the match's ``MatchSnapshot`` as it stands.

The use cases decide who may do this: a person with the player role starts a match, and
a participant or an admin reads one. The routes map the request and the result, and
nothing else.
"""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response

from backgammon_protocol import (
    IDENTIFIER_PATTERN,
    MAX_IDENTIFIER_LENGTH,
    CreateMatchRequest,
    MatchSnapshot,
)
from backgammon_server.api.errors import NO_SESSION, documented_refusal
from backgammon_server.api.paths import API_PREFIX, match_path
from backgammon_server.api.sessions import principal_dependency
from backgammon_server.api.views import new_match, snapshot_view, wire_response
from backgammon_server.application import (
    GetMatchSnapshot,
    MatchId,
    Principal,
    ResolvePrincipal,
    StartMatch,
    UserId,
)

__all__ = ["matches_router"]


def matches_router(
    start_match: StartMatch,
    get_match_snapshot: GetMatchSnapshot,
    resolve_principal: ResolvePrincipal,
    random_bot_id: UserId,
) -> APIRouter:
    """Build the router that starts and loads matches.

    :param start_match: Starts a match.
    :param get_match_snapshot: Reads a match.
    :param resolve_principal: Resolves the session cookie.
    :param random_bot_id: The user of the bot that ``random`` names.
    """
    router = APIRouter(prefix=API_PREFIX, tags=["matches"])
    current_principal = principal_dependency(resolve_principal)

    @router.post(
        "/matches",
        operation_id="start_match",
        status_code=HTTPStatus.CREATED,
        response_model=MatchSnapshot,
        response_description="The new match, between games, at `seq` 1.",
        summary="Start a match",
        description=(
            "Starts a match against the Random bot (the user plays White) or in "
            "hot-seat (the user plays both sides), to a number of points with the "
            "Crawford rule, or for money with or without the Jacoby rule. The match "
            "starts between games; `Location` names it."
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
                "the player role."
            ),
            HTTPStatus.UNPROCESSABLE_CONTENT: documented_refusal(
                "`INVALID_MESSAGE`: the body is not a valid `CreateMatchRequest`; or "
                "`NOT_FOUND`: the opponent names no bot."
            ),
        },
    )
    async def start_new_match(
        request: CreateMatchRequest,
        principal: Annotated[Principal, Depends(current_principal)],
    ) -> Response:
        """Start the match the request asks for."""
        snapshot = await start_match.execute(
            principal, new_match(request, random_bot_id=random_bot_id)
        )
        return wire_response(
            snapshot_view(snapshot),
            status_code=HTTPStatus.CREATED,
            headers={"Location": match_path(snapshot.match_id)},
        )

    @router.get(
        "/matches/{match_id}",
        operation_id="load_match",
        response_model=MatchSnapshot,
        response_description="The match as it stands.",
        summary="Load a match",
        description=(
            "Returns the match as it stands: its seats, and its state after its last "
            "event, whose `seq` the snapshot carries."
        ),
        responses={
            HTTPStatus.UNAUTHORIZED: documented_refusal(NO_SESSION),
            HTTPStatus.FORBIDDEN: documented_refusal(
                "`FORBIDDEN`: the user holds no seat in the match and is not an admin."
            ),
            HTTPStatus.NOT_FOUND: documented_refusal(
                "`NOT_FOUND`: no match has this id."
            ),
            HTTPStatus.UNPROCESSABLE_CONTENT: documented_refusal(
                "`INVALID_MESSAGE`: the match id is not a valid identifier."
            ),
        },
    )
    async def load_match(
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
    ) -> Response:
        """Return the match as it stands."""
        snapshot = await get_match_snapshot.execute(principal, MatchId(match_id))
        return wire_response(snapshot_view(snapshot))

    return router
