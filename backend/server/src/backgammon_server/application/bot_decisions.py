"""Use case: the decisions a bot owes, across all its matches (BG-50).

An outside bot holds client seats (BG-22 Q007), so the match sessions tell it what to
decide as they tell a browser: a :class:`~backgammon_server.application.seats.
PendingDecision` for each decision one of its seats owes. A browser asks one match at a
time, on that match's socket; a bot asks for all of its matches at once, on the Bot
API's long-poll or socket.

:class:`ListBotDecisions` finds the bot's unfinished matches in the store (BG-36's
query) and asks each match's session for the decisions the bot owes now, building the
sessions that are not live, as a ``hello`` does: a match a restart interrupted, or whose
session retired when idle, goes on when its bot asks.
"""

import logging
from typing import Final

from backgammon_server.application.access import require_bot_player
from backgammon_server.application.errors import MatchSessionClosedError
from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import MatchId
from backgammon_server.application.logs import event
from backgammon_server.application.match_sessions import MatchSessions
from backgammon_server.application.ports import UnitOfWorkFactory
from backgammon_server.application.seats import PendingDecision

__all__ = ["ListBotDecisions", "owed_decisions"]

_LOGGER: Final = logging.getLogger(__name__)


class ListBotDecisions:
    """Return what a bot must decide now, in every match it plays.

    :param unit_of_work: Opens the unit of work that lists the bot's matches.
    :param sessions: The match sessions, which know what each seat owes.
    """

    __slots__ = ("_sessions", "_unit_of_work")

    def __init__(
        self, *, unit_of_work: UnitOfWorkFactory, sessions: MatchSessions
    ) -> None:
        """Keep the ports."""
        self._unit_of_work = unit_of_work
        self._sessions = sessions

    async def execute(self, principal: Principal) -> tuple[PendingDecision, ...]:
        """Return the decisions the bot owes now.

        A match that cannot be loaded is logged and skipped, so that one broken match
        never hides the others.

        :param principal: Who asks: a bot with the player role.
        :return: The decisions, oldest match first; none when the bot waits on no
            seat of its own.
        :raises RoleRequiredError: If the principal is a person, or may not play.
        :raises MatchSessionClosedError: If the server is shutting down.
        """
        require_bot_player(principal)
        async with self._unit_of_work() as uow:
            playing = await uow.matches.unfinished(user_id=principal.user_id)
        decisions: list[PendingDecision] = []
        for match_id in playing:
            decisions.extend(await owed_decisions(self._sessions, principal, match_id))
        return tuple(decisions)


async def owed_decisions(
    sessions: MatchSessions, principal: Principal, match_id: MatchId
) -> tuple[PendingDecision, ...]:
    """Return the decisions a bot owes in one match; none if it cannot be loaded.

    A match that cannot be loaded is logged, so that one broken match never hides the
    others from the bot's polls and lists.

    :param sessions: The match sessions, which build a session when none is live.
    :param principal: The bot.
    :param match_id: The match.
    :raises MatchSessionClosedError: If the server is shutting down.
    """
    try:
        return await sessions.pending_decisions(principal, match_id)
    except MatchSessionClosedError:
        raise
    except Exception:  # one broken match must not hide the others
        _LOGGER.exception(
            "match %s of bot %s cannot be loaded; its decisions wait",
            match_id,
            principal.user_id,
            extra=event("bot.match_unloadable", bot_id=principal.user_id),
        )
        return ()
