"""Use case: an outside bot starts a match against a built-in bot (BG-50).

People start their matches (:class:`~backgammon_server.application.start_match.
StartMatch`), and bots are seated by them: this is the one exception. A bot may start a
match against a built-in bot, one that decides inside the server through an agent
(ADR-012), so that it can play without a person; people are never matched with outside
bots (the scope change of 2026-12-24). The built-in bots are the catalogue's (BG-63):
every rung of the ladder, while it is available.

The start is one unit of work, like a person's, then the match's session is built and
started at once: between games the built-in bot's seat acts, so the session starts the
first game itself, and the bot learns its first decision through the decision bus
without asking for it.

A bot plays at most :data:`MAX_MATCHES_IN_PROGRESS` matches at once (an abuse limit,
FR-608), and, as a guest, one match against a metered bot such as Claude (BG-65): starts
are checked and recorded one at a time, so that concurrent requests cannot pass the
limit together. A bot with levels plays at its default difficulty.
"""

import asyncio
from typing import Final

from backgammon_engine import Side
from backgammon_server.application.access import require_bot_player
from backgammon_server.application.catalogue import Catalogue, seat_of
from backgammon_server.application.errors import BotNotFoundError, TooManyMatchesError
from backgammon_server.application.identity import Principal
from backgammon_server.application.match_sessions import MatchSessions
from backgammon_server.application.matches import MatchSnapshot
from backgammon_server.application.ports import (
    Clock,
    EventPublisher,
    IdSource,
    UnitOfWorkFactory,
)
from backgammon_server.application.start_match import (
    AgainstBot,
    NewMatch,
    check_metered_limit,
    players_of,
    record_new_match,
    seat_difficulty,
)

__all__ = ["MAX_MATCHES_IN_PROGRESS", "StartBotMatch"]

MAX_MATCHES_IN_PROGRESS: Final = 10
"""How many unfinished matches a bot may play at once (spec BG-50, Q009)."""


class StartBotMatch:
    """Start a match between a bot and a built-in bot, and set it going.

    :param unit_of_work: Opens the unit of work.
    :param publisher: Publishes ``MatchCreated`` after the commit.
    :param clock: Gives the creation time.
    :param ids: Gives the match's id.
    :param sessions: Builds and starts the new match's session.
    :param catalogue: The built-in bots: those that decide in the server.
    :param most_in_progress: How many unfinished matches a bot may play at once.
    :raises ValueError: If ``most_in_progress`` is below 1.
    """

    __slots__ = (
        "_catalogue",
        "_clock",
        "_ids",
        "_lock",
        "_most",
        "_publisher",
        "_sessions",
        "_unit_of_work",
    )

    def __init__(  # noqa: PLR0913 (the ports and the limit, all keyword-only)
        self,
        *,
        unit_of_work: UnitOfWorkFactory,
        publisher: EventPublisher,
        clock: Clock,
        ids: IdSource,
        sessions: MatchSessions,
        catalogue: Catalogue,
        most_in_progress: int = MAX_MATCHES_IN_PROGRESS,
    ) -> None:
        """Keep the ports and the limit."""
        if most_in_progress < 1:
            msg = f"a bot may play at least one match at once, not {most_in_progress}"
            raise ValueError(msg)
        self._unit_of_work = unit_of_work
        self._publisher = publisher
        self._clock = clock
        self._ids = ids
        self._sessions = sessions
        self._catalogue = catalogue
        self._most = most_in_progress
        self._lock = asyncio.Lock()

    async def execute(self, principal: Principal, request: NewMatch) -> MatchSnapshot:
        """Start the match, start its session, and return the match as it was created.

        :param principal: Who starts it: a bot with the player role.
        :param request: The settings, and the built-in bot to play; the bot plays the
            side the request names, White unless told.
        :return: The new match: version 1, between games, with both players.
        :raises RoleRequiredError: If the principal is a person, or may not play.
        :raises BotNotFoundError: If the opponent is not a bot of the catalogue.
        :raises BotUnavailableError: If the built-in bot cannot play now.
        :raises TooManyMatchesError: If the bot already plays
            :data:`MAX_MATCHES_IN_PROGRESS` unfinished matches, or, against a metered
            bot, already plays one against a metered bot.
        :raises MatchSessionClosedError: If the server is shutting down; the match is
            stored, and its session starts on the bot's next call.
        """
        require_bot_player(principal)
        opponent = request.opponent
        if not isinstance(opponent, AgainstBot):
            msg = "a bot never plays itself in hot-seat: it plays a built-in bot"
            raise BotNotFoundError(msg)
        bot = await seat_of(self._catalogue, opponent.bot_id)
        async with self._lock, self._unit_of_work() as uow:
            playing = await uow.matches.unfinished(user_id=principal.user_id)
            if len(playing) >= self._most:
                msg = (
                    f"{principal.display_name} ({principal.user_id}) already plays "
                    f"{len(playing)} matches, the most a bot may play at once: "
                    "finish one first"
                )
                raise TooManyMatchesError(msg)
            if bot.metered:
                records = [await uow.matches.get(match_id) for match_id in playing]
                opponents = [
                    record.seats.black
                    if record.seats.white == principal.user_id
                    else record.seats.white
                    for record in filter(None, records)
                ]
                await check_metered_limit(self._catalogue, principal, opponents)
            white, black = await players_of(uow, principal, opponent)
            difficulty = seat_difficulty(bot, opponent.difficulty)
            bot_white = opponent.bot_side is Side.WHITE
            snapshot, recorded = await record_new_match(
                uow,
                match_id=self._ids.new_match_id(),
                settings=request.settings,
                white=white,
                black=black,
                now=self._clock.now(),
                white_difficulty=difficulty if bot_white else None,
                black_difficulty=None if bot_white else difficulty,
            )
            await uow.commit()
        await self._publisher.publish(snapshot.match_id, recorded)
        await self._sessions.session(snapshot.match_id)
        return snapshot
