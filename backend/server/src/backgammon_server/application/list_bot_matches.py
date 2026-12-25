"""Use case: a bot lists its own matches, newest first, page by page (BG-60).

An outside bot has no lobby to find a match in (ADR-010): it lists the matches where it
holds a seat, the ones it started itself and the ones the operator set up for it, in
progress and finished. The pages are BG-44's: the history read model, a keyset cursor,
and the same lines as a guest's history (:func:`~backgammon_server.application.
summaries.summarise`), each with whether the match waits on the bot now.

That is the match sessions' knowledge, as for the decisions a poll lists
(:class:`~backgammon_server.application.bot_decisions.ListBotDecisions`): a match in
progress asks its session, building it when it is not live, and a match that cannot be
loaded is logged and listed as owing nothing, so that one broken match never hides the
others.
"""

from backgammon_server.application.access import require_bot_player
from backgammon_server.application.bot_decisions import owed_decisions
from backgammon_server.application.bot_matches import BotMatchLine, BotMatchPage
from backgammon_server.application.history import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    HistoryCursor,
)
from backgammon_server.application.identity import Principal
from backgammon_server.application.match_sessions import MatchSessions
from backgammon_server.application.ports import UnitOfWorkFactory
from backgammon_server.application.summaries import summarise

__all__ = ["ListBotMatches"]


class ListBotMatches:
    """List the matches where a bot holds a seat, newest first.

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

    async def execute(
        self,
        principal: Principal,
        *,
        limit: int = DEFAULT_PAGE_SIZE,
        after: HistoryCursor | None = None,
    ) -> BotMatchPage:
        """Return a page of the bot's matches.

        :param principal: Whose matches they are: the bot's own, never another's.
        :param limit: How many matches the page lists, from 1 to :data:`MAX_PAGE_SIZE`.
        :param after: The previous page's ``next_cursor``; ``None`` for the first page.
        :raises RoleRequiredError: If the principal is a person, or may not play.
        :raises ValueError: If ``limit`` is out of range.
        :raises UserNotFoundError: If a seat's user is missing, which only corrupt data
            can cause.
        :raises MatchSessionClosedError: If the server is shutting down.
        """
        require_bot_player(principal)
        if not 1 <= limit <= MAX_PAGE_SIZE:
            msg = f"a page lists 1 to {MAX_PAGE_SIZE} matches, not {limit}"
            raise ValueError(msg)
        async with self._unit_of_work() as uow:
            found = await uow.matches.history(
                principal.user_id, limit=limit + 1, before=after
            )
            page = found[:limit]
            summaries = await summarise(uow, page, principal.user_id)
        lines = [
            BotMatchLine(
                summary=summary,
                owes_decision=not summary.finished
                and bool(
                    await owed_decisions(
                        self._sessions, principal, summary.entry.match_id
                    )
                ),
            )
            for summary in summaries
        ]
        return BotMatchPage(
            matches=tuple(lines),
            next_cursor=page[-1].cursor if len(found) > limit else None,
        )
