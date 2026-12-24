"""Use case: read a match, as its players see it.

The delivery layer serves the snapshot when a match is loaded (BG-23) and sends it on a
reconnect after a long gap (BG-24). Its state folds the events the stored snapshot has
not folded yet, so it is always the match as it stands; its turn id is the one the
next command must carry.
"""

from backgammon_server.application.access import require_reader
from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import MatchId
from backgammon_server.application.loading import load_match, load_players
from backgammon_server.application.matches import MatchSnapshot
from backgammon_server.application.ports import UnitOfWorkFactory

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
            white, black = await load_players(uow, loaded.record)
        return MatchSnapshot(
            match_id=match_id,
            white=white,
            black=black,
            state=loaded.state,
            version=loaded.version,
        )
