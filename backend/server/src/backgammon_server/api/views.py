"""Application values to wire values, and wire bodies to responses.

The routes never build a wire value by hand (ADR-006, Z200): the protocol's models and
mappers write every body, and these functions only bridge the application's values to
them. They are pure, so each mapping is tested on its own:

- :func:`user_view`: a principal or a seat's player, as a ``UserView``;
- :func:`snapshot_view`: the application's match snapshot, as the protocol's, whose
  ``seq`` is the match's version;
- :func:`summary_view`, :func:`history_view` and :func:`replay_view`: a line of a
  guest's history, a page of it, and a page of a replay (BG-44);
- :func:`new_match`: a ``CreateMatchRequest``, as the application's ``NewMatch``;
- :func:`bot_new_match` and :func:`bot_decision_view`: the Bot API's request to play
  a built-in bot, and a decision a bot owes, as the protocol's ``BotDecision`` (BG-50);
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
from backgammon_engine import MatchSettings, Phase
from backgammon_server.api.cursors import encode_cursor
from backgammon_server.application import (
    AgainstBot,
    HistoryPage,
    HotSeat,
    MatchReplay,
    MatchResult,
    MatchSnapshot,
    MatchSummary,
    NewMatch,
    Opponent,
    PendingDecision,
    Player,
    Principal,
    UserId,
    UserKind,
)

__all__ = [
    "JSON_MEDIA_TYPE",
    "MATCH_RESULTS",
    "USER_KINDS",
    "bot_decision_view",
    "bot_new_match",
    "history_view",
    "new_match",
    "replay_view",
    "snapshot_view",
    "summary_view",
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


MATCH_RESULTS: Final[Mapping[MatchResult, wire.MatchResult]] = MappingProxyType(
    {MatchResult.WON: "won", MatchResult.LOST: "lost"}
)
"""The wire's name of each result of a match for the user who held one seat."""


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


def _seats_view(white: Player, black: Player) -> wire.SeatsView:
    """Return who sits on each side, as the wire shows them."""
    return wire.SeatsView(white=user_view(white), black=user_view(black))


def summary_view(summary: MatchSummary) -> wire.MatchSummary:
    """Return a line of a user's history: the match as that user sees it.

    :param summary: The match's history entry, its players and the user's sides.
    :return: The line: opponent, format, score, status and result, and the times.
    """
    entry = summary.entry
    match_format: wire.MatchToPoints | wire.MoneySession = (
        wire.MoneySession(type="money", jacoby=entry.jacoby)
        if entry.length is None
        else wire.MatchToPoints(type="match", length=entry.length)
    )
    return wire.MatchSummary(
        match_id=entry.match_id,
        seats=_seats_view(summary.white, summary.black),
        opponent=None if summary.opponent is None else user_view(summary.opponent),
        format=match_format,
        score=wire.ScoreView(white=entry.score.white, black=entry.score.black),
        status="finished" if summary.finished else "in_progress",
        winner=None if entry.winner is None else wire.SIDES[entry.winner],
        result=None if summary.result is None else MATCH_RESULTS[summary.result],
        started_at=entry.started_at,
        finished_at=summary.finished_at,
    )


def history_view(page: HistoryPage) -> wire.MatchHistory:
    """Return a page of a user's history, with the opaque cursor of the next page.

    :param page: The page the use case read.
    """
    cursor = page.next_cursor
    return wire.MatchHistory(
        matches=tuple(summary_view(summary) for summary in page.matches),
        next_cursor=None if cursor is None else encode_cursor(cursor),
    )


def replay_view(replay: MatchReplay) -> wire.MatchReplay:
    """Return a page of a match's replay, its frames built by the protocol's mapper.

    :param replay: The page the use case read.
    :return: The match's seats and settings, whether it is over, its version, the
        frames, and where the next page starts.
    """
    over = replay.state.phase is Phase.MATCH_OVER
    return wire.MatchReplay(
        match_id=replay.match_id,
        seats=_seats_view(replay.white, replay.black),
        settings=wire.settings_view(replay.state.settings),
        status="finished" if over else "in_progress",
        version=replay.version,
        frames=tuple(
            wire.replay_frame(frame.recorded.seq, frame.recorded.event, frame.state)
            for frame in replay.frames
        ),
        next_after=replay.next_after,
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


def bot_new_match(request: wire.BotMatchRequest) -> NewMatch:
    """Return the match a bot asks for, as the application starts it (BG-50).

    :param request: The request's body: a built-in bot's id, and a format as people
        have.
    :return: The settings and the opponent; the bot plays White.
    """
    return NewMatch(
        settings=_settings(request.format),
        opponent=AgainstBot(bot_id=UserId(request.opponent)),
    )


def bot_decision_view(decision: PendingDecision) -> wire.BotDecision:
    """Return a decision a bot owes, as the Bot API sends it (BG-50).

    :param decision: The decision, from the match's session.
    :return: The decision with its match, the match view and, for a play, the
        numbered legal plays.
    """
    return wire.bot_decision(
        decision.match_id, decision.state, decision.side, turn_id=decision.turn_id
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
