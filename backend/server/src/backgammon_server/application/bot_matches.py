"""A bot's matches as the Bot API reads them: a list line, a page, and one in detail.

An outside bot finds its matches without a lobby (ADR-010, BG-60): the ones it started
itself and the ones the operator set up for it. The values here are what the two reads
return; the delivery layer turns them into the protocol's bodies.

- :class:`BotMatchLine`: one match from the bot's side: BG-44's history line, and
  whether the match waits on the bot now;
- :class:`BotMatchPage`: a page of lines, newest first, with the cursor of the next;
- :class:`BotMatchReport`: one match in detail: its line, the match as it stands and the
  decision the bot owes.
"""

from dataclasses import dataclass

from backgammon_engine import MatchState, Side
from backgammon_server.application.history import HistoryCursor, MatchSummary
from backgammon_server.application.matches import Player
from backgammon_server.application.seats import PendingDecision

__all__ = ["BotMatchLine", "BotMatchPage", "BotMatchReport"]


@dataclass(frozen=True, slots=True, kw_only=True)
class BotMatchLine:
    """A match from its bot's side.

    :param summary: The match's history line: its entry, its players and the bot's
        side. A bot holds one seat in each of its matches.
    :param owes_decision: Whether the match waits on the bot now; never once it is over.
    """

    summary: MatchSummary
    owes_decision: bool

    @property
    def side(self) -> Side:
        """The side the bot plays.

        :raises ValueError: If the bot holds both seats, which no use case seats.
        """
        (side,) = self.summary.sides
        return side

    @property
    def opponent(self) -> Player:
        """The player on the other side: a built-in bot or another outside bot."""
        return self.summary.black if self.side is Side.WHITE else self.summary.white


@dataclass(frozen=True, slots=True, kw_only=True)
class BotMatchPage:
    """A page of a bot's matches.

    :param matches: The lines, newest first.
    :param next_cursor: Where the next, older page starts; ``None`` on the last page.
    """

    matches: tuple[BotMatchLine, ...]
    next_cursor: HistoryCursor | None


@dataclass(frozen=True, slots=True, kw_only=True)
class BotMatchReport:
    """One of a bot's matches in detail.

    :param line: The match from the bot's side.
    :param state: The match as it stands.
    :param version: The ``seq`` of the last event folded into ``state``.
    :param decision: What the bot owes now, if it owes anything: current when it was
        read, which a command that answers it later may find has passed.
    """

    line: BotMatchLine
    state: MatchState
    version: int
    decision: PendingDecision | None
