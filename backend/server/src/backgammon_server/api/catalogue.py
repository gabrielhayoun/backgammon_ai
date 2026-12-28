"""The catalogue of built-in bots: ``GET /api/v1/bots`` (spec BG-63).

The route answers the bots a match can be played against, in order of strength, each
with its rung, whether it can play now and its rating when the ratings report has one.
It holds nothing private, so it needs no session and answers only 200: the page that
shows it may load before its guest has a cookie. A bot's ``id`` is what
``POST /api/v1/matches`` takes as its ``opponent``.
"""

from http import HTTPStatus

from fastapi import APIRouter, Response

from backgammon_protocol import BotCatalogue
from backgammon_server.api.paths import API_PREFIX
from backgammon_server.api.views import catalogue_view, wire_response
from backgammon_server.application import ListBotCatalogue

__all__ = ["catalogue_router"]


def catalogue_router(list_bot_catalogue: ListBotCatalogue) -> APIRouter:
    """Build the router of the catalogue.

    :param list_bot_catalogue: Lists the built-in bots.
    """
    router = APIRouter(prefix=API_PREFIX, tags=["catalogue"])

    @router.get(
        "/bots",
        operation_id="list_bots",
        status_code=HTTPStatus.OK,
        response_model=BotCatalogue,
        response_description="The built-in bots, weakest first.",
        summary="List the built-in bots",
        description=(
            "Lists the bots that play inside the server, weakest first: each with its "
            "`id`, name, a one-line summary, its `rung` on the ladder, whether it is "
            "`available` now and, when the offline ratings report has an entry for it, "
            "its FIBS rating, the matches behind it and its points per game against "
            "PubEval with the 95% interval. A bot's `id` is what "
            "`POST /api/v1/matches` takes as its `opponent`. A bot with levels lists "
            "its `difficulties` and its `default_difficulty`. The paid bots, Claude's "
            "and ChatGPT's, one per model, are listed only while the server can call "
            "their provider: an API key is set, the operator's kill switch is off and "
            "the day's budget allows a call. It needs no session."
        ),
    )
    async def list_bots() -> Response:
        """Return the built-in bots in order of strength."""
        return wire_response(catalogue_view(await list_bot_catalogue.execute()))

    return router
