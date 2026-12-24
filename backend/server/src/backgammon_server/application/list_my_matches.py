"""Use case: list a guest's own matches, newest first, page by page (FR-207, US-10).

The principal lists its own matches and nobody else's (ADR-010): the matches where it
holds a seat, bot matches and hot-seat matches included. The store pages them by a
keyset cursor (:class:`~backgammon_server.application.history.HistoryCursor`), so a
match started between two requests shifts nothing.
"""

from backgammon_server.application.errors import UserNotFoundError
from backgammon_server.application.history import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    HistoryCursor,
    HistoryPage,
    MatchSummary,
)
from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import UserId
from backgammon_server.application.matches import Player
from backgammon_server.application.ports import UnitOfWorkFactory

__all__ = ["ListMyMatches"]


class ListMyMatches:
    """List the matches where the principal holds a seat, newest first.

    :param unit_of_work: Opens the unit of work.
    """

    __slots__ = ("_unit_of_work",)

    def __init__(self, *, unit_of_work: UnitOfWorkFactory) -> None:
        """Keep the port."""
        self._unit_of_work = unit_of_work

    async def execute(
        self,
        principal: Principal,
        *,
        limit: int = DEFAULT_PAGE_SIZE,
        after: HistoryCursor | None = None,
    ) -> HistoryPage:
        """Return a page of the principal's matches.

        :param principal: Whose history it is: the principal's own, never another's.
        :param limit: How many matches the page lists, from 1 to :data:`MAX_PAGE_SIZE`.
        :param after: The previous page's ``next_cursor``; ``None`` for the first page.
        :raises ValueError: If ``limit`` is out of range.
        :raises UserNotFoundError: If a seat's user is missing, which only corrupt data
            can cause.
        """
        if not 1 <= limit <= MAX_PAGE_SIZE:
            msg = f"a page lists 1 to {MAX_PAGE_SIZE} matches, not {limit}"
            raise ValueError(msg)
        async with self._unit_of_work() as uow:
            found = await uow.matches.history(
                principal.user_id, limit=limit + 1, before=after
            )
            page = found[:limit]
            players: dict[UserId, Player] = {}
            for entry in page:
                for user_id in (entry.seats.white, entry.seats.black):
                    if user_id not in players:
                        user = await uow.users.get(user_id)
                        if user is None:
                            msg = (
                                f"match {entry.match_id} seats user {user_id}, who "
                                "does not exist"
                            )
                            raise UserNotFoundError(msg)
                        players[user_id] = Player.of(user)
        return HistoryPage(
            matches=tuple(
                MatchSummary(
                    entry=entry,
                    white=players[entry.seats.white],
                    black=players[entry.seats.black],
                    sides=entry.seats.sides_of(principal.user_id),
                )
                for entry in page
            ),
            next_cursor=page[-1].cursor if len(found) > limit else None,
        )
