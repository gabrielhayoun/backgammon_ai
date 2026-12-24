"""Use case: a participant's place in a match, before it plays the match live (BG-24).

The match's WebSocket channel serves the people who hold its seats, and nobody else:
spectators arrive in M4. :class:`GetParticipation` checks that the principal holds a
seat, and returns what the channel needs to serve it: the sides it holds (both in
hot-seat) and the players of both sides, whose presence it reports.

Reading a match through REST also admits administrators
(:class:`~backgammon_server.application.get_match_snapshot.GetMatchSnapshot`); taking
part in it does not.
"""

from dataclasses import dataclass

from backgammon_engine import Side
from backgammon_server.application.access import require_participant
from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import MatchId
from backgammon_server.application.loading import load_match, load_players
from backgammon_server.application.matches import Player
from backgammon_server.application.ports import UnitOfWorkFactory

__all__ = ["GetParticipation", "Participation"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Participation:
    """A participant's place in a match: the sides it holds, and who plays each side.

    :param match_id: The match.
    :param sides: The sides the participant holds: one, or both in hot-seat.
    :param white: The player of White.
    :param black: The player of Black.
    """

    match_id: MatchId
    sides: frozenset[Side]
    white: Player
    black: Player


class GetParticipation:
    """Check that a principal holds a seat in a match, and return its place in it.

    :param unit_of_work: Opens the unit of work.
    """

    __slots__ = ("_unit_of_work",)

    def __init__(self, *, unit_of_work: UnitOfWorkFactory) -> None:
        """Keep the port."""
        self._unit_of_work = unit_of_work

    async def execute(self, principal: Principal, match_id: MatchId) -> Participation:
        """Return the principal's place in the match.

        :param principal: Who asks: a participant.
        :param match_id: The match.
        :raises MatchNotFoundError: If there is no such match.
        :raises NotAParticipantError: If the principal holds no seat in it, whatever its
            roles.
        :raises UserNotFoundError: If a seat's user is missing, which only corrupt data
            can cause.
        """
        async with self._unit_of_work() as uow:
            loaded = await load_match(uow.matches, match_id)
            sides = require_participant(principal, loaded.record)
            white, black = await load_players(uow, loaded.record)
        return Participation(match_id=match_id, sides=sides, white=white, black=black)
