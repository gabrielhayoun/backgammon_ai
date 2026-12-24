"""Use case: read a match, as its players see it.

The delivery layer serves the snapshot when a match is loaded (BG-23) and sends it on a
reconnect after a long gap (BG-24). Its state folds the events the stored snapshot has
not folded yet, so it is always the match as it stands; its turn id is the one the
next command must carry.
"""

from backgammon_server.application.access import require_reader
from backgammon_server.application.errors import UserNotFoundError
from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import MatchId, UserId
from backgammon_server.application.loading import load_match
from backgammon_server.application.matches import MatchSnapshot, Player
from backgammon_server.application.ports import UnitOfWork, UnitOfWorkFactory

__all__ = ["GetMatchSnapshot"]


class GetMatchSnapshot:
    """Read a match: its players, its state and its version.

    :param unit_of_work: Opens the unit of work.
    """

    __slots__ = ("_unit_of_work",)

    def __init__(self, *, unit_of_work: UnitOfWorkFactory) -> None:
        """Keep the port."""
        self._unit_of_work = unit_of_work

    async def execute(self, principal: Principal, match_id: MatchId) -> MatchSnapshot:
        """Return the match as it stands.

        :param principal: Who reads it: a participant or an admin.
        :param match_id: The match.
        :raises MatchNotFoundError: If there is no such match.
        :raises NotAParticipantError: If the principal may not read it.
        :raises UserNotFoundError: If a seat's user is missing, which only corrupt
            data can cause.
        """
        async with self._unit_of_work() as uow:
            loaded = await load_match(uow.matches, match_id)
            require_reader(principal, loaded.record)
            seats = loaded.record.seats
            white = await _player(uow, match_id, seats.white)
            black = await _player(uow, match_id, seats.black)
        return MatchSnapshot(
            match_id=match_id,
            white=white,
            black=black,
            state=loaded.state,
            version=loaded.version,
        )


async def _player(uow: UnitOfWork, match_id: MatchId, user_id: UserId) -> Player:
    """Return the player in a seat of ``match_id``."""
    user = await uow.users.get(user_id)
    if user is None:
        msg = f"match {match_id} seats user {user_id}, who does not exist"
        raise UserNotFoundError(msg)
    return Player.of(user)
