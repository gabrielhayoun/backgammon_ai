"""The lines of a user's history: a page of entries with their players (BG-44, BG-60).

A guest lists its own matches (:class:`~backgammon_server.application.
list_my_matches.ListMyMatches`) and a bot lists its own (:class:`~backgammon_server.
application.list_bot_matches.ListBotMatches`): both read a page of the history read
model, and both turn it into :class:`~backgammon_server.application.history.
MatchSummary` lines, with the players' names, from the user's side. :func:`summarise` is
that one step.
"""

from collections.abc import Sequence

from backgammon_server.application.errors import UserNotFoundError
from backgammon_server.application.history import HistoryEntry, MatchSummary
from backgammon_server.application.ids import UserId
from backgammon_server.application.matches import Player
from backgammon_server.application.ports import UnitOfWork

__all__ = ["summarise"]


async def summarise(
    uow: UnitOfWork, entries: Sequence[HistoryEntry], user_id: UserId
) -> tuple[MatchSummary, ...]:
    """Return the lines of ``entries``, each from ``user_id``'s side.

    :param uow: The unit of work in progress.
    :param entries: A page of the user's history.
    :param user_id: Whose history it is.
    :raises UserNotFoundError: If a seat's user is missing, which only corrupt data can
        cause.
    """
    players: dict[UserId, Player] = {}
    for entry in entries:
        for seat in (entry.seats.white, entry.seats.black):
            if seat not in players:
                user = await uow.users.get(seat)
                if user is None:
                    msg = (
                        f"match {entry.match_id} seats user {seat}, who does not exist"
                    )
                    raise UserNotFoundError(msg)
                players[seat] = Player.of(user)
    return tuple(
        MatchSummary(
            entry=entry,
            white=players[entry.seats.white],
            black=players[entry.seats.black],
            sides=entry.seats.sides_of(user_id),
        )
        for entry in entries
    )
