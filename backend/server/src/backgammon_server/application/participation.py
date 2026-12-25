"""Use case: a participant's place in a match, before it plays the match live (BG-24).

The match's WebSocket channel serves the people who hold its seats, and the watchers of
an exhibition between two built-in bots (BG-67, ADR-017), and nobody else.
:class:`GetParticipation` checks that the principal holds a seat, and returns what the
channel needs to serve it: the sides it holds (both in hot-seat) and the players of both
sides, whose presence it reports. :class:`GetWatching` returns the same for a watcher of
an exhibition, who holds no side.

Reading a match through REST also admits administrators
(:class:`~backgammon_server.application.get_match_snapshot.GetMatchSnapshot`); taking
part in it does not.
"""

from dataclasses import dataclass

from backgammon_engine import Side
from backgammon_server.application.access import require_participant
from backgammon_server.application.errors import NotAParticipantError
from backgammon_server.application.identity import Principal, UserKind
from backgammon_server.application.ids import MatchId
from backgammon_server.application.loading import load_match, load_players
from backgammon_server.application.matches import Player
from backgammon_server.application.ports import UnitOfWorkFactory

__all__ = ["GetParticipation", "GetWatching", "Participation"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Participation:
    """A participant's place in a match: the sides it holds, and who plays each side.

    :param match_id: The match.
    :param sides: The sides the participant holds: one, or both in hot-seat; none for a
        watcher of an exhibition.
    :param white: The player of White.
    :param black: The player of Black.
    """

    match_id: MatchId
    sides: frozenset[Side]
    white: Player
    black: Player

    @property
    def is_watcher(self) -> bool:
        """Whether this is a watcher's place: it holds no side, and acts for none."""
        return not self.sides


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


class GetWatching:
    """Return a watcher's place in an exhibition between two built-in bots.

    Anyone may watch such a match; the use case checks that it is one.

    :param unit_of_work: Opens the unit of work.
    """

    __slots__ = ("_unit_of_work",)

    def __init__(self, *, unit_of_work: UnitOfWorkFactory) -> None:
        """Keep the port."""
        self._unit_of_work = unit_of_work

    async def execute(self, principal: Principal, match_id: MatchId) -> Participation:
        """Return the place of ``principal`` as a watcher of the match.

        The match must be an exhibition, and both its seats must be held by bots: the
        flag is set by the start of an exhibition alone, and the second check keeps a
        watcher out of a person's match whatever the flag says.

        :param principal: Who asks: anyone with a session.
        :param match_id: The match.
        :return: The match's players, and no side.
        :raises MatchNotFoundError: If there is no such match.
        :raises NotAParticipantError: If the match is not an exhibition between two
            bots; the message does not say which.
        :raises UserNotFoundError: If a seat's user is missing, which only corrupt data
            can cause.
        """
        async with self._unit_of_work() as uow:
            loaded = await load_match(uow.matches, match_id)
            white, black = await load_players(uow, loaded.record)
        bots = white.kind is UserKind.BOT and black.kind is UserKind.BOT
        if not (loaded.record.is_exhibition and bots):
            msg = (
                f"{principal.display_name} ({principal.user_id}) may not watch match "
                f"{match_id}: it holds no seat in it, and only an exhibition between "
                "two built-in bots is watched"
            )
            raise NotAParticipantError(msg)
        return Participation(
            match_id=match_id, sides=frozenset(), white=white, black=black
        )
