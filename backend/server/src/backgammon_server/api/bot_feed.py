"""The decisions each bot owes, as they arise: what the Bot API waits on (BG-50).

Outside bots hold client seats, so the match sessions announce their decisions on the
decision bus, as they do a browser's (BG-22 Q007). :class:`BotFeed` listens to it, and
hands each decision to whoever follows its bot: the bot's sockets and its waiting
polls. Nothing here reads the store while it waits (ADR-005's single instance): a poll
asks :class:`~backgammon_server.application.ListBotDecisions` once, then again only
when the bus says that something changed for its bot.

A **poll** (:meth:`BotFeed.wait`) answers at once with the decisions the bot owes now,
or waits for one, or gives up after its time; each token may have one waiting poll at a
time (an abuse limit, Q009). Its waiting is an :class:`asyncio.Event` with a timeout,
so the event loop never blocks, and its subscription and slot are released however it
ends: answered, timed out, or cancelled because its client went away.
"""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Final, Protocol

from backgammon_server.application import (
    AuthenticatedBot,
    BotTokenId,
    ListBotDecisions,
    PendingDecision,
    RateLimitedError,
    UserId,
)

__all__ = ["BotFeed", "DecisionSubscriber"]

_SMALLEST_WAIT: Final = timedelta(milliseconds=1)
"""The wait a refused poll is told when the poll it collides with is about to end."""


class DecisionSubscriber(Protocol):
    """Something that follows a bot's decisions: a socket, or a waiting poll."""

    def notify(self, decision: PendingDecision) -> None:
        """Take a decision the bot now owes; never waits.

        :param decision: The decision, as the match's session announced it.
        """


class _Bell:
    """A waiting poll's subscription: rung whenever its bot owes something new."""

    __slots__ = ("_rung",)

    def __init__(self) -> None:
        self._rung = asyncio.Event()

    def notify(self, decision: PendingDecision) -> None:  # noqa: ARG002 (any decision)
        """Ring: something changed for the bot."""
        self.ring()

    def ring(self) -> None:
        """Wake the poll, which looks again."""
        self._rung.set()

    async def wait(self, within: float) -> bool:
        """Wait for a ring, at most ``within`` seconds; tell whether it rang.

        A ring that came before the call counts; the bell is cleared for the next.
        """
        try:
            async with asyncio.timeout(within):
                await self._rung.wait()
        except TimeoutError:
            return False
        self._rung.clear()
        return True


class BotFeed:
    """The bots' decisions, from the decision bus to the bots' sockets and polls.

    The composition root adds it to the decision bus, through
    :class:`~backgammon_server.api.bot_channels.BotChannels`.

    :param list_decisions: Lists the decisions a bot owes across its matches.
    """

    __slots__ = ("_list", "_subscribers", "_waiting", "closed")

    def __init__(self, list_decisions: ListBotDecisions) -> None:
        """Start with nobody following any bot."""
        self._list = list_decisions
        self._subscribers: dict[UserId, list[DecisionSubscriber]] = {}
        self._waiting: dict[BotTokenId, float] = {}
        self.closed = False
        """Whether the feed has closed, because the server is stopping."""

    @property
    def waiting(self) -> frozenset[BotTokenId]:
        """The tokens that have a poll waiting now."""
        return frozenset(self._waiting)

    def followed(self, user_id: UserId) -> int:
        """Return how many sockets and polls follow the bot ``user_id`` now.

        :param user_id: The bot.
        """
        return len(self._subscribers.get(user_id, ()))

    def subscribe(self, user_id: UserId, subscriber: DecisionSubscriber) -> None:
        """Hand ``subscriber`` every decision the bot ``user_id`` owes from now on.

        :param user_id: The bot.
        :param subscriber: Its socket or its poll.
        """
        self._subscribers.setdefault(user_id, []).append(subscriber)

    def unsubscribe(self, user_id: UserId, subscriber: DecisionSubscriber) -> None:
        """Stop handing ``subscriber`` the bot's decisions; it may never have joined.

        :param user_id: The bot.
        :param subscriber: Its socket or its poll.
        """
        subscribers = self._subscribers.get(user_id)
        if subscribers is None or subscriber not in subscribers:
            return
        subscribers.remove(subscriber)
        if not subscribers:
            del self._subscribers[user_id]

    async def on_decision(self, decision: PendingDecision) -> None:
        """Hand a decision the match sessions announce to whoever follows its bot.

        A decision of a seat nobody follows here, such as a person's, is ignored.

        :param decision: The decision a client seat now owes.
        """
        for subscriber in tuple(self._subscribers.get(decision.user_id, ())):
            subscriber.notify(decision)

    async def wait(
        self, caller: AuthenticatedBot, *, seconds: float
    ) -> tuple[PendingDecision, ...]:
        """Return the decisions the bot owes, waiting up to ``seconds`` for one.

        :param caller: The bot and the token it called with.
        :param seconds: How long to wait when it owes nothing now; 0 answers at once.
        :return: The decisions, oldest match first; none when the time ran out, or
            when the server is stopping.
        :raises RateLimitedError: If the token already has a poll waiting, and this
            one would wait too; the wait is the time that poll has left.
        :raises ApplicationError: As
            :class:`~backgammon_server.application.ListBotDecisions` does.
        """
        deadline = asyncio.get_running_loop().time() + seconds
        bell = _Bell()
        with (
            self._slot(caller.token_id, deadline, waits=seconds > 0),
            self._following(caller.principal.user_id, bell),
        ):
            decisions = await self._list.execute(caller.principal)
            while not decisions and await self._rang(bell, deadline):
                decisions = await self._list.execute(caller.principal)
        return decisions

    def close(self) -> None:
        """End every waiting poll at once: the server is stopping."""
        self.closed = True
        for subscribers in tuple(self._subscribers.values()):
            for subscriber in tuple(subscribers):
                if isinstance(subscriber, _Bell):
                    subscriber.ring()

    async def _rang(self, bell: _Bell, deadline: float) -> bool:
        """Wait for the poll's bell until ``deadline``; tell whether to look again.

        Not once the time has run out, nor once the feed has closed.
        """
        left = deadline - asyncio.get_running_loop().time()
        if self.closed or left <= 0:
            return False
        return await bell.wait(left) and not self.closed

    @contextmanager
    def _slot(
        self, token: BotTokenId, deadline: float, *, waits: bool
    ) -> Iterator[None]:
        """Hold the token's one waiting slot while the poll may wait.

        :raises RateLimitedError: If another poll of the token holds it.
        """
        if not waits:
            yield
            return
        held = self._waiting.get(token)
        if held is not None:
            left = timedelta(seconds=held - asyncio.get_running_loop().time())
            msg = (
                "this bot token already has a poll waiting: wait for its answer, or "
                "poll with wait=0"
            )
            raise RateLimitedError(msg, retry_after=max(left, _SMALLEST_WAIT))
        self._waiting[token] = deadline
        try:
            yield
        finally:
            del self._waiting[token]

    @contextmanager
    def _following(self, user_id: UserId, bell: _Bell) -> Iterator[None]:
        """Subscribe the poll's bell to its bot while the poll runs."""
        self.subscribe(user_id, bell)
        try:
            yield
        finally:
            self.unsubscribe(user_id, bell)
