"""Use cases: the arena's exhibitions between two bots, started and listed (BG-67).

An **exhibition** is a match between two bots of the catalogue, which a guest starts and
anyone may watch (ADR-017): both seats are agent seats, so the match plays itself, paced
(:mod:`backgammon_server.infrastructure.arena`), and when it ends it is an ordinary
stored match whose replay anyone reads. Each seat is checked through BG-63's
:func:`~backgammon_server.application.catalogue.seat_of`, so a paid bot such as Claude
is offered only while the operator's kill switch is off and the day's budget allows a
call (BG-65), and it plays at the difficulty its seat was started with.

Limits keep the show from hurting the product, checked and recorded one start at a time:

- the arena holds at most :attr:`ExhibitionLimits.matches` exhibitions in progress (0
  turns it off), and a guest has one;
- at most :attr:`ExhibitionLimits.paid` of them have a paid seat, which with the shared
  money cap bounds what a day of exhibitions can cost.

An exhibition is in progress while it is unfinished and was written within
:attr:`ExhibitionLimits.active_within`: a paced match writes every few seconds, so a
silent one is dead and must not hold a place.
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from backgammon_engine import MatchSettings, Phase
from backgammon_server.application.access import require_human_player
from backgammon_server.application.catalogue import (
    Catalogue,
    Difficulty,
    seat_of,
)
from backgammon_server.application.errors import BotNotFoundError, TooManyMatchesError
from backgammon_server.application.history import HistoryEntry
from backgammon_server.application.identity import Principal, UserKind
from backgammon_server.application.ids import UserId
from backgammon_server.application.loading import load_players
from backgammon_server.application.logs import bind, event
from backgammon_server.application.match_sessions import MatchSessions
from backgammon_server.application.matches import MatchRecord, Player, Seats
from backgammon_server.application.metrics import NO_METRICS, Metrics
from backgammon_server.application.ports import (
    Clock,
    EventPublisher,
    IdSource,
    UnitOfWork,
    UnitOfWorkFactory,
)
from backgammon_server.application.start_match import (
    record_new_match,
    seat_difficulty,
)

_LOGGER: Final = logging.getLogger(__name__)

__all__ = [
    "DEFAULT_ARENA_MATCHES",
    "DEFAULT_EXHIBITION_LIMIT",
    "DEFAULT_PAID_EXHIBITIONS",
    "EXHIBITION_ACTIVE_WITHIN",
    "MAX_EXHIBITIONS_PER_GUEST",
    "MAX_EXHIBITION_LIMIT",
    "Exhibition",
    "ExhibitionLimits",
    "ExhibitionSeat",
    "ListExhibitions",
    "NewExhibition",
    "StartExhibition",
]

DEFAULT_ARENA_MATCHES: Final = 2
"""How many exhibitions the arena holds in progress at once unless told otherwise."""

DEFAULT_PAID_EXHIBITIONS: Final = 1
"""How many exhibitions with a paid seat the arena holds in progress at once unless
told otherwise: with the shared money cap, what bounds the cost of the show."""

MAX_EXHIBITIONS_PER_GUEST: Final = 1
"""How many exhibitions in progress one guest may have."""

EXHIBITION_ACTIVE_WITHIN: Final = timedelta(minutes=10)
"""How recently an unfinished exhibition must have been written to count as in
progress."""

DEFAULT_EXHIBITION_LIMIT: Final = 20
"""How many exhibitions a list holds when the caller does not say."""

MAX_EXHIBITION_LIMIT: Final = 50
"""The most exhibitions a list holds: the same bound as the protocol's."""

_SCANNED: Final = 50
"""How many of the newest exhibitions are looked at to count those in progress."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ExhibitionLimits:
    """How many exhibitions may play at once.

    :param matches: The most exhibitions in progress at once; 0 turns the arena off.
    :param paid: The most of them with a paid seat; 0 refuses every paid exhibition.
    :param per_guest: The most a guest has in progress.
    :param active_within: How recently an unfinished exhibition must have been written
        to count as in progress.
    :raises ValueError: If a count is negative or ``active_within`` is not positive.
    """

    matches: int = DEFAULT_ARENA_MATCHES
    paid: int = DEFAULT_PAID_EXHIBITIONS
    per_guest: int = MAX_EXHIBITIONS_PER_GUEST
    active_within: timedelta = EXHIBITION_ACTIVE_WITHIN

    def __post_init__(self) -> None:
        """Refuse a negative count and a window that is not positive."""
        if min(self.matches, self.paid, self.per_guest) < 0:
            msg = (
                "an exhibition limit is a count from 0, not "
                f"{self.matches}, {self.paid} and {self.per_guest}"
            )
            raise ValueError(msg)
        if self.active_within <= timedelta(0):
            msg = (
                "an exhibition stays in progress for a positive time, "
                f"not {self.active_within}"
            )
            raise ValueError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class ExhibitionSeat:
    """One side of an exhibition: a bot of the catalogue, and how hard it plays.

    :param bot_id: The bot.
    :param difficulty: How hard it plays, if it has levels; its default when ``None``,
        and ignored for a bot without levels.
    """

    bot_id: UserId
    difficulty: Difficulty | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class NewExhibition:
    """What a guest asks for when it starts an exhibition.

    Colours only label the sides: the opening roll decides who moves first.

    :param settings: How the match is played.
    :param white: The bot that plays White.
    :param black: The bot that plays Black.
    """

    settings: MatchSettings
    white: ExhibitionSeat
    black: ExhibitionSeat


@dataclass(frozen=True, slots=True, kw_only=True)
class Exhibition:
    """An exhibition as the arena lists it: its line, its players and its cost class.

    :param entry: The match's line: seats with their difficulties, format, score, winner
        and times.
    :param white: The player of White.
    :param black: The player of Black.
    :param paid: Whether a paid model plays in it, under the operator's guards.
    """

    entry: HistoryEntry
    white: Player
    black: Player
    paid: bool

    @property
    def finished(self) -> bool:
        """Whether a side has won the match."""
        return self.entry.finished


def _in_progress(record: MatchRecord, *, cutoff: datetime) -> bool:
    """Tell whether an exhibition counts as in progress: unfinished, written lately."""
    return record.state.phase is not Phase.MATCH_OVER and record.updated_at > cutoff


async def _is_paid(catalogue: Catalogue, record: MatchRecord) -> bool:
    """Tell whether a paid bot holds a seat of the match."""
    for user_id in (record.seats.white, record.seats.black):
        bot = await catalogue.find(user_id)
        if bot is not None and bot.metered:
            return True
    return False


class StartExhibition:
    """Start an exhibition between two bots of the catalogue, and set it going.

    :param unit_of_work: Opens the unit of work.
    :param publisher: Publishes ``MatchCreated`` after the commit.
    :param clock: Gives the creation time and the window of "in progress".
    :param ids: Gives the match's id.
    :param sessions: Builds and starts the new match's session.
    :param catalogue: The built-in bots, which say which can play and which are paid.
    :param limits: How many exhibitions may play at once.
    :param metrics: Counts each exhibition started (BG-74).
    """

    __slots__ = (
        "_catalogue",
        "_clock",
        "_ids",
        "_limits",
        "_lock",
        "_metrics",
        "_publisher",
        "_sessions",
        "_unit_of_work",
    )

    def __init__(  # noqa: PLR0913 (the ports and the limits, all keyword-only)
        self,
        *,
        unit_of_work: UnitOfWorkFactory,
        publisher: EventPublisher,
        clock: Clock,
        ids: IdSource,
        sessions: MatchSessions,
        catalogue: Catalogue,
        limits: ExhibitionLimits | None = None,
        metrics: Metrics = NO_METRICS,
    ) -> None:
        """Keep the ports and the limits."""
        self._unit_of_work = unit_of_work
        self._publisher = publisher
        self._clock = clock
        self._ids = ids
        self._sessions = sessions
        self._catalogue = catalogue
        self._limits = ExhibitionLimits() if limits is None else limits
        self._metrics = metrics
        self._lock = asyncio.Lock()

    async def execute(self, principal: Principal, request: NewExhibition) -> Exhibition:
        """Start the exhibition, start its session, and return it as it was created.

        :param principal: Who starts it: a person with the player role.
        :param request: The settings and the two bots.
        :return: The new exhibition: version 1, between games.
        :raises RoleRequiredError: If the principal is a bot, or may not play.
        :raises BotNotFoundError: If a side is not a bot of the catalogue.
        :raises BotUnavailableError: If a bot cannot play now: a paid bot while the kill
            switch is on or the day's budget is spent.
        :raises TooManyMatchesError: If the arena is off or full, the guest has an
            exhibition in progress already, or the paid exhibitions are all playing.
        :raises MatchSessionClosedError: If the server is shutting down; the match is
            stored, and the startup sweeper resumes it.
        """
        require_human_player(principal)
        bots = [
            await seat_of(self._catalogue, request.white.bot_id),
            await seat_of(self._catalogue, request.black.bot_id),
        ]
        paid = any(bot.metered for bot in bots)
        async with self._lock, self._unit_of_work() as uow:
            await self._check_limits(uow, principal, paid=paid)
            white = await _bot(uow, request.white.bot_id)
            black = await _bot(uow, request.black.bot_id)
            seats = Seats(
                white=white.user_id,
                black=black.user_id,
                white_difficulty=seat_difficulty(bots[0], request.white.difficulty),
                black_difficulty=seat_difficulty(bots[1], request.black.difficulty),
            )
            now = self._clock.now()
            snapshot, recorded = await record_new_match(
                uow,
                match_id=self._ids.new_match_id(),
                settings=request.settings,
                white=white,
                black=black,
                now=now,
                white_difficulty=seats.white_difficulty,
                black_difficulty=seats.black_difficulty,
                exhibition_by=principal.user_id,
            )
            await uow.commit()
        with bind(match_id=str(snapshot.match_id)):
            _LOGGER.info(
                "%s started the exhibition %s: %s against %s",
                principal.user_id,
                snapshot.match_id,
                white.user_id,
                black.user_id,
                extra=event(
                    "arena.started",
                    user_id=principal.user_id,
                    white=white.user_id,
                    black=black.user_id,
                    paid=paid,
                ),
            )
        self._metrics.exhibition_started(paid=paid)
        await self._publisher.publish(snapshot.match_id, recorded)
        await self._sessions.session(snapshot.match_id)
        return Exhibition(
            entry=HistoryEntry(
                match_id=snapshot.match_id,
                seats=seats,
                length=request.settings.length,
                jacoby=request.settings.jacoby,
                score=snapshot.state.score,
                winner=None,
                started_at=now,
                updated_at=now,
            ),
            white=white,
            black=black,
            paid=paid,
        )

    async def _check_limits(
        self, uow: UnitOfWork, principal: Principal, *, paid: bool
    ) -> None:
        """Refuse a start the arena's limits do not allow."""
        limits = self._limits
        if limits.matches < 1:
            msg = (
                "the arena is closed: the operator set BG_ARENA_MATCHES to 0, so no "
                "exhibition starts"
            )
            raise TooManyMatchesError(msg)
        cutoff = self._clock.now() - limits.active_within
        live = [
            record
            for record in await uow.matches.exhibitions(limit=_SCANNED)
            if _in_progress(record, cutoff=cutoff)
        ]
        if len(live) >= limits.matches:
            msg = (
                f"the arena already holds {len(live)} exhibitions, the most it plays "
                "at once: watch one, or try again when one ends"
            )
            raise TooManyMatchesError(msg)
        mine = sum(record.exhibition_by == principal.user_id for record in live)
        if mine >= limits.per_guest:
            msg = (
                f"{principal.display_name} already has an exhibition in progress, the "
                "most a guest may have: wait for it to end"
            )
            raise TooManyMatchesError(msg)
        if paid:
            playing = sum([await _is_paid(self._catalogue, record) for record in live])
            if playing >= limits.paid:
                msg = (
                    f"the arena already plays {playing} exhibitions with a paid model, "
                    "the most it plays at once: wait for one to end"
                )
                raise TooManyMatchesError(msg)


async def _bot(uow: UnitOfWork, bot_id: UserId) -> Player:
    """Return the player of a bot's seat.

    :raises BotNotFoundError: If the user is missing or is no bot.
    """
    user = await uow.users.get(bot_id)
    if user is None or user.kind is not UserKind.BOT:
        msg = f"no bot has id {bot_id}"
        raise BotNotFoundError(msg)
    return Player.of(user)


class ListExhibitions:
    """List the exhibitions, the live and the recent, newest first, for anyone.

    :param unit_of_work: Opens the unit of work.
    :param catalogue: The built-in bots, which say which exhibitions have a paid seat.
    """

    __slots__ = ("_catalogue", "_unit_of_work")

    def __init__(
        self, *, unit_of_work: UnitOfWorkFactory, catalogue: Catalogue
    ) -> None:
        """Keep the ports."""
        self._unit_of_work = unit_of_work
        self._catalogue = catalogue

    async def execute(
        self, *, limit: int = DEFAULT_EXHIBITION_LIMIT
    ) -> tuple[Exhibition, ...]:
        """Return the newest exhibitions.

        An exhibition holds no person's data, so nobody's identity is needed.

        :param limit: How many to list, from 1 to :data:`MAX_EXHIBITION_LIMIT`.
        :raises ValueError: If ``limit`` is out of range.
        :raises UserNotFoundError: If a seat's user is missing, which only corrupt data
            can cause.
        """
        if not 1 <= limit <= MAX_EXHIBITION_LIMIT:
            msg = f"a list holds 1 to {MAX_EXHIBITION_LIMIT} exhibitions, not {limit}"
            raise ValueError(msg)
        async with self._unit_of_work() as uow:
            records = await uow.matches.exhibitions(limit=limit)
            players = [await load_players(uow, record) for record in records]
        return tuple(
            [
                Exhibition(
                    entry=HistoryEntry.of(record),
                    white=white,
                    black=black,
                    paid=await _is_paid(self._catalogue, record),
                )
                for record, (white, black) in zip(records, players, strict=True)
            ]
        )
