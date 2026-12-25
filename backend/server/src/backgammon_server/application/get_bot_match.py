"""Use case: a bot reads one of its matches in detail (BG-60).

The detail is the bot's view of a match: its line (the opponent, the score, the
result from the bot's side), the match as it stands, and the decision the bot owes now,
with the numbered legal plays for a play. BG-50's snapshot read stays for the event
log's view; this one answers what an outside AI asks to carry on: what does my match
need from me?

A bot reads only its own matches. Another's, a guest's and one that does not exist are
refused alike, with one message, so that the answer never tells whether a match exists.
"""

from dataclasses import replace

from backgammon_server.application.access import require_bot_player
from backgammon_server.application.bot_matches import BotMatchLine, BotMatchReport
from backgammon_server.application.errors import MatchNotFoundError
from backgammon_server.application.history import HistoryEntry, MatchSummary
from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import MatchId
from backgammon_server.application.loading import load_match, load_players
from backgammon_server.application.match_sessions import MatchSessions
from backgammon_server.application.ports import UnitOfWorkFactory

__all__ = ["GetBotMatch"]


class GetBotMatch:
    """Read one match where a bot holds a seat.

    :param unit_of_work: Opens the unit of work.
    :param sessions: The match sessions, which know what each seat owes.
    """

    __slots__ = ("_sessions", "_unit_of_work")

    def __init__(
        self, *, unit_of_work: UnitOfWorkFactory, sessions: MatchSessions
    ) -> None:
        """Keep the ports."""
        self._unit_of_work = unit_of_work
        self._sessions = sessions

    async def execute(self, principal: Principal, match_id: MatchId) -> BotMatchReport:
        """Return the match as the bot sees it.

        :param principal: Who reads: a bot with a seat in the match.
        :param match_id: The match.
        :raises RoleRequiredError: If the principal is a person, or may not play.
        :raises MatchNotFoundError: If there is no such match, or the bot holds no seat
            in it: the message is the same.
        :raises UserNotFoundError: If a seat's user is missing, which only corrupt data
            can cause.
        :raises MatchSessionClosedError: If the server is shutting down.
        """
        require_bot_player(principal)
        async with self._unit_of_work() as uow:
            loaded = await load_match(uow.matches, match_id)
            record = loaded.record
            sides = record.seats.sides_of(principal.user_id)
            if not sides:
                msg = f"no match has id {match_id}"
                raise MatchNotFoundError(msg)
            white, black = await load_players(uow, record)
        entry = HistoryEntry.of(
            replace(record, state=loaded.state, version=loaded.version)
        )
        summary = MatchSummary(entry=entry, white=white, black=black, sides=sides)
        decision = None
        if not summary.finished:
            owed = await self._sessions.pending_decisions(principal, match_id)
            decision = owed[0] if owed else None
        return BotMatchReport(
            line=BotMatchLine(summary=summary, owes_decision=decision is not None),
            state=loaded.state,
            version=loaded.version,
            decision=decision,
        )
