"""Use case: start a match against a bot, or in hot-seat (FR-110).

Starting a match is one command, and one unit of work: the engine decides
``CreateMatch``, and the match's row and its first event, ``MatchCreated`` at ``seq`` 1,
are committed together, then published. The match starts between games: its first game
starts with a turn command, ``StartNextGame``, like every later one.

Bots are users. Starting a match against a bot only seats the bot's user; deciding for
it is the match session's job (BG-22), which acts with the bot's own principal. The
bot must be one of the catalogue's, and available (:func:`~backgammon_server.
application.catalogue.seat_of`, BG-63): people are never matched with outside bots
(ADR-010).

A guest plays at most :data:`MAX_BOT_MATCHES_IN_PROGRESS` matches against bots at once
(an abuse limit, FR-608, spec BG-63, Q008). A match counts while it is unfinished and
was written within :data:`ACTIVE_WITHIN`: a guest who closes the tab leaves a match
that nothing ends, and it must not lock the guest out for good. Hot-seat matches never
count. Bot starts are checked and recorded one at a time, so that concurrent requests
cannot pass the limit together.

:func:`players_of` and :func:`record_new_match` are the steps a start takes in its unit
of work; :class:`~backgammon_server.application.start_bot_match.StartBotMatch`, an
outside bot's start, takes them too (BG-50).
"""

import asyncio
from contextlib import AbstractAsyncContextManager, nullcontext
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from backgammon_engine import CreateMatch, MatchDecider, MatchSettings, SeatId, Side
from backgammon_server.application.access import require_human_player
from backgammon_server.application.catalogue import Catalogue, seat_of
from backgammon_server.application.errors import BotNotFoundError, TooManyMatchesError
from backgammon_server.application.identity import Principal, UserKind
from backgammon_server.application.ids import MatchId, UserId
from backgammon_server.application.matches import (
    MatchRecord,
    MatchSnapshot,
    Player,
    RecordedEvent,
    Seats,
)
from backgammon_server.application.ports import (
    Clock,
    EventPublisher,
    IdSource,
    UnitOfWork,
    UnitOfWorkFactory,
)

__all__ = [
    "ACTIVE_WITHIN",
    "MAX_BOT_MATCHES_IN_PROGRESS",
    "AgainstBot",
    "HotSeat",
    "NewMatch",
    "Opponent",
    "StartMatch",
    "players_of",
    "record_new_match",
]

_DECIDER: Final = MatchDecider()
"""The engine's decider; it holds no state, so one serves every match."""

MAX_BOT_MATCHES_IN_PROGRESS: Final = 5
"""How many matches against bots a guest may have in progress at once (spec BG-63,
Q008)."""

ACTIVE_WITHIN: Final = timedelta(hours=1)
"""How recently an unfinished match must have been written to count as in progress:
a match nobody has touched for longer is abandoned."""

_SCANNED: Final = 50
"""How many of a guest's newest matches are looked at to count those in progress."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AgainstBot:
    """Play against a bot.

    :param bot_id: The bot's user.
    :param side: The side the principal plays; the bot plays the other. Colours only
        label the sides: the opening roll decides who moves first.
    """

    bot_id: UserId
    side: Side = Side.WHITE


@dataclass(frozen=True, slots=True, kw_only=True)
class HotSeat:
    """Play both sides on one device: the principal holds both seats."""


type Opponent = AgainstBot | HotSeat
"""Whom the principal plays against."""


@dataclass(frozen=True, slots=True, kw_only=True)
class NewMatch:
    """What a principal asks for when it starts a match.

    :param settings: How the match is played: its length or a money game, and its
        rules.
    :param opponent: A bot, or the principal itself in hot-seat.
    """

    settings: MatchSettings
    opponent: Opponent


class StartMatch:
    """Create a match, seat its players, and record its creation.

    :param unit_of_work: Opens the unit of work.
    :param publisher: Publishes ``MatchCreated`` after the commit.
    :param clock: Gives the creation time.
    :param ids: Gives the match's id.
    :param catalogue: The built-in bots a guest may play against.
    :param most_bot_matches: How many matches against bots a guest may have in
        progress.
    :param active_within: How recently an unfinished match must have been written to
        count as in progress.
    :raises ValueError: If ``most_bot_matches`` is below 1 or ``active_within`` is not
        positive.
    """

    __slots__ = (
        "_active_within",
        "_catalogue",
        "_clock",
        "_ids",
        "_lock",
        "_most",
        "_publisher",
        "_unit_of_work",
    )

    def __init__(  # noqa: PLR0913 (the ports and the limits, all keyword-only)
        self,
        *,
        unit_of_work: UnitOfWorkFactory,
        publisher: EventPublisher,
        clock: Clock,
        ids: IdSource,
        catalogue: Catalogue,
        most_bot_matches: int = MAX_BOT_MATCHES_IN_PROGRESS,
        active_within: timedelta = ACTIVE_WITHIN,
    ) -> None:
        """Keep the ports and the limits."""
        if most_bot_matches < 1:
            msg = f"a guest may play at least one match at once, not {most_bot_matches}"
            raise ValueError(msg)
        if active_within <= timedelta(0):
            msg = f"a match stays in progress for a positive time, not {active_within}"
            raise ValueError(msg)
        self._unit_of_work = unit_of_work
        self._publisher = publisher
        self._clock = clock
        self._ids = ids
        self._catalogue = catalogue
        self._most = most_bot_matches
        self._active_within = active_within
        self._lock = asyncio.Lock()

    async def execute(self, principal: Principal, request: NewMatch) -> MatchSnapshot:
        """Start the match, and return it as its readers see it.

        :param principal: Who starts it: a person with the player role.
        :param request: The settings and the opponent.
        :return: The new match: version 1, between games, with both players.
        :raises RoleRequiredError: If the principal is a bot, or may not play.
        :raises BotNotFoundError: If the opponent is not a bot of the catalogue.
        :raises BotUnavailableError: If the bot cannot play now.
        :raises TooManyMatchesError: If the principal already has
            :data:`MAX_BOT_MATCHES_IN_PROGRESS` matches against bots in progress.
        """
        require_human_player(principal)
        opponent = request.opponent
        guard: AbstractAsyncContextManager[object] = nullcontext()
        if isinstance(opponent, AgainstBot):
            await seat_of(self._catalogue, opponent.bot_id)
            guard = self._lock
        async with guard, self._unit_of_work() as uow:
            if isinstance(opponent, AgainstBot):
                await self._check_limit(uow, principal)
            white, black = await players_of(uow, principal, opponent)
            snapshot, recorded = await record_new_match(
                uow,
                match_id=self._ids.new_match_id(),
                settings=request.settings,
                white=white,
                black=black,
                now=self._clock.now(),
            )
            await uow.commit()
        await self._publisher.publish(snapshot.match_id, recorded)
        return snapshot

    async def _check_limit(self, uow: UnitOfWork, principal: Principal) -> None:
        """Refuse a principal that plays as many matches against bots as it may."""
        cutoff = self._clock.now() - self._active_within
        newest = await uow.matches.history(principal.user_id, limit=_SCANNED)
        playing = [
            entry
            for entry in newest
            if not entry.finished
            and entry.seats.white != entry.seats.black
            and entry.updated_at > cutoff
        ]
        if len(playing) >= self._most:
            msg = (
                f"{principal.display_name} already plays {len(playing)} matches "
                "against bots, the most a guest may play at once: finish one first"
            )
            raise TooManyMatchesError(msg)


async def players_of(
    uow: UnitOfWork, principal: Principal, opponent: Opponent
) -> tuple[Player, Player]:
    """Return the players of White and Black: the principal and its opponent.

    :param uow: The unit of work in progress.
    :param principal: Who starts the match.
    :param opponent: A bot, which plays the side the principal does not, or the
        principal itself in hot-seat.
    :raises BotNotFoundError: If the opponent is not a bot user.
    """
    me = Player(
        user_id=principal.user_id,
        display_name=principal.display_name,
        kind=principal.kind,
    )
    if isinstance(opponent, HotSeat):
        return me, me
    bot = await uow.users.get(opponent.bot_id)
    if bot is None or bot.kind is not UserKind.BOT:
        msg = f"no bot has id {opponent.bot_id}"
        raise BotNotFoundError(msg)
    them = Player.of(bot)
    return (me, them) if opponent.side is Side.WHITE else (them, me)


async def record_new_match(  # noqa: PLR0913 (one match's parts, all keyword-only)
    uow: UnitOfWork,
    *,
    match_id: MatchId,
    settings: MatchSettings,
    white: Player,
    black: Player,
    now: datetime,
) -> tuple[MatchSnapshot, tuple[RecordedEvent, ...]]:
    """Record a new match in a unit of work: its row and ``MatchCreated``, at ``seq`` 1.

    The caller commits, then publishes the event; the match starts between games.

    :param uow: The unit of work in progress.
    :param match_id: The new match's id.
    :param settings: How it is played.
    :param white: The player of White.
    :param black: The player of Black.
    :param now: When it is created.
    :return: The new match as its readers see it, and its first event as recorded.
    """
    create = CreateMatch(
        settings=settings, white=SeatId(white.user_id), black=SeatId(black.user_id)
    )
    (created,) = _DECIDER.decide(None, create)
    state = _DECIDER.evolve(None, created)
    await uow.matches.add(
        MatchRecord(
            match_id=match_id,
            seats=Seats(white=white.user_id, black=black.user_id),
            state=state,
            version=1,
            created_at=now,
            updated_at=now,
        )
    )
    recorded = await uow.matches.append(
        match_id, (created,), expected_version=0, cmd_id=None, recorded_at=now
    )
    snapshot = MatchSnapshot(
        match_id=match_id, white=white, black=black, state=state, version=1
    )
    return snapshot, recorded
