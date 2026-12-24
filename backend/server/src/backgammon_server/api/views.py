"""Application values to wire values, and wire bodies to responses.

The routes never build a wire value by hand (ADR-006, Z200): the protocol's models and
mappers write every body, and these functions only bridge the application's values to
them. They are pure, so each mapping is tested on its own:

- :func:`user_view`: a principal or a seat's player, as a ``UserView``;
- :func:`snapshot_view`: the application's match snapshot, as the protocol's, whose
  ``seq`` is the match's version;
- :func:`new_match`: a ``CreateMatchRequest``, as the application's ``NewMatch``;
- :func:`wire_response`: any wire model, as a JSON response written by
  ``model_dump_json()``.

The protocol's models are strict, so a response carries the text the protocol writes,
and FastAPI neither validates it again nor serialises it a second time; the routes still
name the model as their ``response_model``, for the OpenAPI document.
"""

from collections.abc import Mapping
from http import HTTPStatus
from types import MappingProxyType
from typing import Final

from fastapi import Response

import backgammon_protocol as wire
from backgammon_engine import MatchSettings
from backgammon_server.application import (
    AgainstBot,
    HotSeat,
    MatchSnapshot,
    NewMatch,
    Opponent,
    Player,
    Principal,
    UserId,
    UserKind,
)

__all__ = [
    "JSON_MEDIA_TYPE",
    "USER_KINDS",
    "new_match",
    "snapshot_view",
    "user_view",
    "wire_response",
]

JSON_MEDIA_TYPE: Final = "application/json"
"""The media type of every body the API writes."""

USER_KINDS: Final[Mapping[UserKind, wire.UserKind]] = MappingProxyType(
    {
        UserKind.GUEST: "guest",
        UserKind.REGISTERED: "registered",
        UserKind.BOT: "bot",
    }
)
"""The wire's name of each kind of user: renaming a kind in the application fails a
test instead of changing the wire."""


def user_view(user: Principal | Player) -> wire.UserView:
    """Return a user as others see it on the wire.

    :param user: A request's principal, or the player in a seat.
    :return: Its id, its name and its kind.
    """
    return wire.UserView(
        id=user.user_id, display_name=user.display_name, kind=USER_KINDS[user.kind]
    )


def snapshot_view(snapshot: MatchSnapshot) -> wire.MatchSnapshot:
    """Return a match as a client loads it: the protocol's snapshot.

    :param snapshot: The match as the application reads it.
    :return: The snapshot whose ``seq`` is the match's version, the ``seq`` of the last
        event folded into its state.
    """
    seats = wire.SeatsView(
        white=user_view(snapshot.white), black=user_view(snapshot.black)
    )
    return wire.match_snapshot(
        snapshot.match_id, snapshot.version, seats, snapshot.state
    )


def new_match(request: wire.CreateMatchRequest, *, random_bot_id: UserId) -> NewMatch:
    """Return the match a request asks for, as the application starts it.

    A match to points plays the Crawford rule; a money session plays the Jacoby rule if
    it asks for it. The cube limit and the variant are the engine's defaults.

    :param request: The request's body.
    :param random_bot_id: The user of the bot that ``random`` names.
    :return: The settings and the opponent; against a bot, the principal plays White.
    """
    return NewMatch(
        settings=_settings(request.format),
        opponent=_opponent(request.opponent, random_bot_id),
    )


def wire_response(
    body: wire.WireModel,
    *,
    status_code: int = HTTPStatus.OK,
    headers: Mapping[str, str] | None = None,
) -> Response:
    """Return a JSON response whose body is ``body``, written as the protocol writes it.

    :param body: Any of the protocol's models.
    :param status_code: The response's status.
    :param headers: Further headers, such as ``Location``.
    """
    return Response(
        content=body.model_dump_json(),
        status_code=status_code,
        headers=headers,
        media_type=JSON_MEDIA_TYPE,
    )


def _settings(match_format: wire.MatchToPoints | wire.MoneySession) -> MatchSettings:
    """Return the engine's settings for a requested format."""
    if isinstance(match_format, wire.MatchToPoints):
        return MatchSettings(length=match_format.length, crawford=True, jacoby=False)
    return MatchSettings(length=None, crawford=False, jacoby=match_format.jacoby)


def _opponent(opponent: wire.Opponent, random_bot_id: UserId) -> Opponent:
    """Return whom the principal plays: itself in hot-seat, or the Random bot."""
    if opponent == "hot_seat":
        return HotSeat()
    return AgainstBot(bot_id=random_bot_id)
