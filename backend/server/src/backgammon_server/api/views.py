"""Application values to wire values, and wire bodies to responses.

The routes never build a wire value by hand (ADR-006, Z200): the protocol's models and
mappers write every body, and these functions only bridge the application's values to
them. They are pure, so each mapping is tested on its own:

- :func:`user_view`: a principal or a seat's player, as a ``UserView``;
- :func:`snapshot_view`: the application's match snapshot, as the protocol's, whose
  ``seq`` is the match's version;
- :func:`commentary_views`: what the bots said with events, as the protocol's
  ``CommentaryView`` lines, which the match socket and the replay carry (BG-66);
- :func:`summary_view`, :func:`history_view` and :func:`replay_view`: a line of a
  guest's history, a page of it, and a page of a replay (BG-44), whose frames carry
  the network's analysis, which :func:`analysis_view` writes (BG-64), and what the bots
  said with their events (BG-66);
- :func:`new_match`: a ``CreateMatchRequest``, as the application's ``NewMatch``; its
  opponent is ``hot_seat``, ``random`` (the Random bot, as before the catalogue) or a
  bot's id (BG-63);
- :func:`catalogue_view`: the built-in bots in order, as the protocol's ``BotCatalogue``
  (BG-63);
- :func:`bot_new_match` and :func:`bot_decision_view`: the Bot API's request to play
  a built-in bot, and a decision a bot owes, as the protocol's ``BotDecision`` (BG-50);
- :func:`bot_match_line_view`, :func:`bot_matches_view` and
  :func:`bot_match_detail_view`: a bot's list line, a page of them, and one match in
  detail, as the protocol's ``BotMatchSummary``, ``BotMatches`` and ``BotMatchDetail``
  (BG-60);
- :func:`new_exhibition`, :func:`exhibition_view` and :func:`exhibitions_view`: the
  arena's request to start an exhibition between two bots, and an exhibition and the
  list of them, as the protocol's ``ExhibitionSummary`` and ``Exhibitions`` (BG-67);
- :func:`wire_response`: any wire model, as a JSON response written by
  ``model_dump_json()``.

The protocol's models are strict, so a response carries the text the protocol writes,
and FastAPI neither validates it again nor serialises it a second time; the routes still
name the model as their ``response_model``, for the OpenAPI document.
"""

from collections.abc import Iterable, Mapping
from http import HTTPStatus
from types import MappingProxyType
from typing import Final

from fastapi import Response

import backgammon_protocol as wire
from backgammon_engine import MatchSettings, Phase
from backgammon_server.api.cursors import encode_cursor
from backgammon_server.application import (
    AgainstBot,
    BotMatchLine,
    BotMatchPage,
    BotMatchReport,
    BotRating,
    CatalogueListing,
    Commentary,
    Exhibition,
    ExhibitionSeat,
    HistoryEntry,
    HistoryPage,
    HotSeat,
    MatchReplay,
    MatchResult,
    MatchSnapshot,
    MatchSummary,
    NewExhibition,
    NewMatch,
    Opponent,
    PendingDecision,
    Player,
    PositionAnalysis,
    Principal,
    SideChances,
    UserId,
    UserKind,
)

__all__ = [
    "HOT_SEAT",
    "JSON_MEDIA_TYPE",
    "LEGACY_RANDOM",
    "MATCH_RESULTS",
    "USER_KINDS",
    "analysis_view",
    "bot_decision_view",
    "bot_match_detail_view",
    "bot_match_line_view",
    "bot_matches_view",
    "bot_new_match",
    "catalogue_view",
    "commentary_views",
    "exhibition_view",
    "exhibitions_view",
    "history_view",
    "new_exhibition",
    "new_match",
    "replay_view",
    "snapshot_view",
    "summary_view",
    "user_view",
    "wire_response",
]

HOT_SEAT: Final = "hot_seat"
"""The opponent that means the user plays both sides on one device."""

LEGACY_RANDOM: Final = "random"
"""The opponent that named the Random bot before the catalogue: still accepted, for
clients generated from the earlier contract (spec BG-63, Q007)."""

JSON_MEDIA_TYPE: Final = "application/json"
"""The media type of every body the API writes."""

USER_KINDS: Final[Mapping[UserKind, wire.UserKind]] = MappingProxyType(
    {
        UserKind.GUEST: "guest",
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


def commentary_views(lines: Iterable[Commentary]) -> tuple[wire.CommentaryView, ...]:
    """Return what the bots said as the wire carries it, in the order given.

    :param lines: The commentary of an event, or the recent commentary of a match.
    :return: Each line with the event it belongs to, its author, the side the author
        played, its kind and its plain text.
    """
    return tuple(
        wire.CommentaryView(
            seq=line.seq,
            author=line.author,
            side=wire.SIDES[line.side],
            kind=line.kind,
            text=line.text,
        )
        for line in lines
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
    return wire.MatchSummary(
        match_id=entry.match_id,
        seats=_seats_view(summary.white, summary.black),
        opponent=None if summary.opponent is None else user_view(summary.opponent),
        format=_format_of(entry),
        score=wire.ScoreView(white=entry.score.white, black=entry.score.black),
        status="finished" if summary.finished else "in_progress",
        winner=None if entry.winner is None else wire.SIDES[entry.winner],
        result=None if summary.result is None else MATCH_RESULTS[summary.result],
        started_at=entry.started_at,
        finished_at=summary.finished_at,
    )


def _format_of(entry: HistoryEntry) -> wire.MatchToPoints | wire.MoneySession:
    """Return how a match is scored, as the wire shows it."""
    if entry.length is None:
        return wire.MoneySession(type="money", jacoby=entry.jacoby)
    return wire.MatchToPoints(type="match", length=entry.length)


def history_view(page: HistoryPage) -> wire.MatchHistory:
    """Return a page of a user's history, with the opaque cursor of the next page.

    :param page: The page the use case read.
    """
    cursor = page.next_cursor
    return wire.MatchHistory(
        matches=tuple(summary_view(summary) for summary in page.matches),
        next_cursor=None if cursor is None else encode_cursor(cursor),
    )


def analysis_view(analysis: PositionAnalysis) -> wire.PositionAnalysis:
    """Return the network's analysis of a position as the wire writes it.

    :param analysis: Both sides' chances.
    :return: White's and Black's chances, each with its equity.
    """
    return wire.PositionAnalysis(
        white=_side_chances(analysis.white), black=_side_chances(analysis.black)
    )


def _side_chances(chances: SideChances) -> wire.SideChances:
    """Return one side's chances as the wire writes them."""
    return wire.SideChances(
        win=chances.win,
        gammon=chances.gammon,
        backgammon=chances.backgammon,
        equity=chances.equity,
    )


def _analysis_of(replay: MatchReplay, seq: int) -> wire.PositionAnalysis | None:
    """Return the wire's analysis of the frame ``seq``, or ``None`` if it has none."""
    analysis = replay.analysis.get(seq)
    return None if analysis is None else analysis_view(analysis)


def replay_view(replay: MatchReplay) -> wire.MatchReplay:
    """Return a page of a match's replay, its frames built by the protocol's mapper.

    :param replay: The page the use case read.
    :return: The match's seats and settings, whether it is over, its version, the
        frames, each with the analysis of its position if the page has one, and where
        the next page starts.
    """
    over = replay.state.phase is Phase.MATCH_OVER
    return wire.MatchReplay(
        match_id=replay.match_id,
        seats=_seats_view(replay.white, replay.black),
        settings=wire.settings_view(replay.state.settings),
        status="finished" if over else "in_progress",
        version=replay.version,
        frames=tuple(
            wire.replay_frame(
                frame.recorded.seq,
                frame.recorded.event,
                frame.state,
                _analysis_of(replay, frame.recorded.seq),
                commentary_views(frame.recorded.commentary),
            )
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
    :return: The settings and the opponent; against a bot, the principal plays White,
        and the bot plays at the difficulty the request chose, if any.
    """
    return NewMatch(
        settings=_settings(request.format),
        opponent=_opponent(request.opponent, random_bot_id, request.difficulty),
    )


def new_exhibition(request: wire.StartExhibitionRequest) -> NewExhibition:
    """Return the exhibition a request asks for, as the application starts it.

    :param request: The request's body.
    :return: The settings, as a match to points or a money session plays, and the two
        bots with the difficulty each seat chose, if any.
    """
    return NewExhibition(
        settings=_settings(request.format),
        white=ExhibitionSeat(
            bot_id=UserId(request.white), difficulty=request.white_difficulty
        ),
        black=ExhibitionSeat(
            bot_id=UserId(request.black), difficulty=request.black_difficulty
        ),
    )


def exhibition_view(exhibition: Exhibition) -> wire.ExhibitionSummary:
    """Return an exhibition as the arena's list line.

    :param exhibition: The exhibition the use case read.
    :return: Its players, the difficulty of each seat, format, score, status, winner,
        whether a paid model plays, and the times.
    """
    entry = exhibition.entry
    return wire.ExhibitionSummary(
        match_id=entry.match_id,
        white=user_view(exhibition.white),
        black=user_view(exhibition.black),
        white_difficulty=entry.seats.white_difficulty,
        black_difficulty=entry.seats.black_difficulty,
        format=_format_of(entry),
        score=wire.ScoreView(white=entry.score.white, black=entry.score.black),
        status="finished" if exhibition.finished else "in_progress",
        winner=None if entry.winner is None else wire.SIDES[entry.winner],
        paid=exhibition.paid,
        started_at=entry.started_at,
        finished_at=entry.updated_at if exhibition.finished else None,
    )


def exhibitions_view(exhibitions: tuple[Exhibition, ...]) -> wire.Exhibitions:
    """Return the arena's list: the exhibitions as they were read, newest first.

    :param exhibitions: What the use case read.
    """
    return wire.Exhibitions(
        matches=tuple(exhibition_view(exhibition) for exhibition in exhibitions)
    )


def catalogue_view(listing: CatalogueListing) -> wire.BotCatalogue:
    """Return the built-in bots as the protocol's ``BotCatalogue``.

    :param listing: The catalogue's bots, weakest first, and the run behind their
        ratings.
    :return: The same bots in the same order, each with its rating or ``null``, and the
        run, or ``null`` when no report could be read.
    """
    run = listing.ratings_run
    return wire.BotCatalogue(
        bots=tuple(
            wire.CatalogueBot(
                id=bot.id,
                display_name=bot.display_name,
                summary=bot.summary,
                rung=bot.rung,
                available=bot.available,
                rating=None if bot.rating is None else _rating_view(bot.rating),
                difficulties=bot.difficulties,
                default_difficulty=bot.default_difficulty,
                commentary=bot.commentary,
            )
            for bot in listing.bots
        ),
        ratings_run=(
            None
            if run is None
            else wire.RatingsRun(
                as_of=run.as_of,
                match_length=run.match_length,
                matches=run.matches,
                matches_per_pair=run.matches_per_pair,
                cube=run.cube,
            )
        ),
    )


def _rating_view(rating: BotRating) -> wire.BotRating:
    """Return a bot's rating as the protocol's ``BotRating``."""
    versus = rating.vs_pubeval
    return wire.BotRating(
        fibs_rating=rating.fibs_rating,
        matches_played=rating.matches_played,
        matches_won=rating.matches_won,
        vs_pubeval=(
            None
            if versus is None
            else wire.PubEvalRecord(
                games=versus.games,
                points_per_game=versus.points_per_game,
                low=versus.low,
                high=versus.high,
            )
        ),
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


def bot_match_line_view(line: BotMatchLine) -> wire.BotMatchSummary:
    """Return a match as its bot sees it in a list: the protocol's ``BotMatchSummary``.

    :param line: The match's history line from the bot's side, and whether it waits on
        the bot.
    :return: The side the bot plays, its opponent, the format, the score, the status,
        what the bot owes, and, once the match is over, the winner, the result from the
        bot's side and the times.
    """
    summary = line.summary
    entry = summary.entry
    result = summary.result
    return wire.BotMatchSummary(
        match_id=entry.match_id,
        side=wire.SIDES[line.side],
        opponent=user_view(line.opponent),
        format=_format_of(entry),
        score=wire.ScoreView(white=entry.score.white, black=entry.score.black),
        status="finished" if summary.finished else "in_progress",
        owes_decision=line.owes_decision,
        winner=None if entry.winner is None else wire.SIDES[entry.winner],
        result=None if result is None else MATCH_RESULTS[result],
        started_at=entry.started_at,
        finished_at=summary.finished_at,
    )


def bot_matches_view(page: BotMatchPage) -> wire.BotMatches:
    """Return a page of a bot's matches, with the opaque cursor of the next page.

    :param page: The page the use case read.
    """
    cursor = page.next_cursor
    return wire.BotMatches(
        matches=tuple(bot_match_line_view(line) for line in page.matches),
        next_cursor=None if cursor is None else encode_cursor(cursor),
    )


def bot_match_detail_view(report: BotMatchReport) -> wire.BotMatchDetail:
    """Return one of a bot's matches in detail: its line, the view and the decision.

    :param report: The match as the use case read it.
    :return: The line's fields, the ``seq`` of the last event folded into the view, the
        match view, and the decision the bot owes, if it owes one.
    """
    decision = report.decision
    return wire.BotMatchDetail(
        **bot_match_line_view(report.line).model_dump(),
        seq=report.version,
        state=wire.match_view(report.state),
        decision=None if decision is None else bot_decision_view(decision),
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


def _opponent(
    opponent: wire.Opponent,
    random_bot_id: UserId,
    difficulty: wire.Difficulty | None = None,
) -> Opponent:
    """Return whom the principal plays: itself in hot-seat, or a bot by its id.

    ``random`` is the legacy name of the Random bot; whether any other id names a bot
    of the catalogue, and whether it has levels, is the use case's to decide.
    """
    if opponent == HOT_SEAT:
        return HotSeat()
    bot_id = random_bot_id if opponent == LEGACY_RANDOM else UserId(opponent)
    return AgainstBot(bot_id=bot_id, difficulty=difficulty)
