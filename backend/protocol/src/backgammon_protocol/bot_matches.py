"""A bot's matches: its list, and one match in detail (spec BG-60, M001, M002).

An outside bot finds its matches without a lobby (ADR-010): the matches it started
itself, and those the operator set up for it. ``GET /api/v1/bot/matches`` answers
:class:`BotMatches`, a page of :class:`BotMatchSummary` lines, newest first, which pages
as the guest's history does (:class:`~backgammon_protocol.history.MatchHistory`), and
``GET /api/v1/bot/matches/{match_id}/detail`` answers one match as a
:class:`BotMatchDetail`: the line, the match view and the decision the bot owes.

Both are the bot's own view: ``side`` is the side it plays, ``opponent`` the other
player (a built-in bot or another outside bot), and ``result`` says whether it won or
lost. A bot never plays itself, so ``opponent`` is never ``null``.
"""

from typing import Annotated, Self

from pydantic import AwareDatetime, Field, model_validator

from backgammon_protocol.base import WireModel
from backgammon_protocol.bot import BotDecision
from backgammon_protocol.history import MAX_HISTORY_PAGE, PageCursor
from backgammon_protocol.rest import MatchFormat
from backgammon_protocol.snapshot import MatchView, ScoreView, UserView
from backgammon_protocol.vocabulary import Identifier, MatchResult, MatchStatus, Side

__all__ = ["BotMatchDetail", "BotMatchSummary", "BotMatches"]


class BotMatchSummary(WireModel):
    """One line of a bot's matches: who it plays, how, and how it stands or ended."""

    match_id: Identifier
    """The match's id, which the Bot API's other routes take."""

    side: Side
    """The side the bot plays."""

    opponent: UserView
    """The player on the other side: a built-in bot or another outside bot."""

    format: MatchFormat
    """How the match is scored."""

    score: ScoreView
    """The points each side has won so far."""

    status: MatchStatus
    """Whether the match is still being played."""

    owes_decision: bool
    """Whether the match waits on the bot now; always ``false`` once it is finished."""

    winner: Side | None
    """The side that won, once the match is finished; ``null`` before."""

    result: MatchResult | None
    """Whether the bot won or lost, once the match is finished; ``null`` before."""

    started_at: AwareDatetime
    """When the match was created."""

    finished_at: AwareDatetime | None
    """When the match ended, or ``null`` while it is played."""

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        """Refuse a line that disagrees with itself about whether the match is over."""
        over = self.status == "finished"
        if over != (self.winner is not None):
            msg = "a finished match has a winner, and a match in progress has none"
            raise ValueError(msg)
        if over != (self.result is not None):
            msg = "a finished match has a result, and a match in progress has none"
            raise ValueError(msg)
        if over != (self.finished_at is not None):
            msg = "a finished match has an end time, and a match in progress has none"
            raise ValueError(msg)
        if over and self.owes_decision:
            msg = "a finished match waits on nobody"
            raise ValueError(msg)
        return self


class BotMatches(WireModel):
    """A page of a bot's matches, newest first: ``GET /api/v1/bot/matches``'s answer."""

    matches: tuple[BotMatchSummary, ...] = Field(max_length=MAX_HISTORY_PAGE)
    """The matches of this page, newest first."""

    next_cursor: PageCursor | None
    """What to send as ``cursor`` to get the next, older page; ``null`` on the last."""


class BotMatchDetail(BotMatchSummary):
    """One of the bot's matches in detail: its line, the view and the decision owed.

    ``GET /api/v1/bot/matches/{match_id}/detail`` answers it. The ``decision`` is
    current when the server reads it: a command that answers it later may meet
    ``STALE_TURN``.
    """

    seq: Annotated[int, Field(ge=1)]
    """The ``seq`` of the last event folded into ``state``."""

    state: MatchView
    """The match as it stands."""

    decision: BotDecision | None
    """The decision the bot owes, with the numbered legal plays for a play; ``null``
    when the bot owes none, and when the match is over."""

    @model_validator(mode="after")
    def _check_decision(self) -> Self:
        """Refuse a decision that is not the bot's own, or none when one is owed."""
        decision = self.decision
        if (decision is not None) != self.owes_decision:
            msg = "the bot owes a decision exactly when the detail carries one"
            raise ValueError(msg)
        if decision is not None and (
            decision.match_id != self.match_id or decision.side != self.side
        ):
            msg = "the decision must be the bot's own, in this match"
            raise ValueError(msg)
        return self
