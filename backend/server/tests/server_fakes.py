"""Hand-written fakes of the application's ports, for the use-case tests (Z303).

The tests import this module as ``server_fakes``. The fakes are small and honest: the
storage is always the real in-memory database, and these only stand in for chance,
time, ids and delivery, or wrap a unit of work to watch it or to race it.
"""

from collections.abc import Awaitable, Callable, Collection, Iterator, Sequence
from datetime import datetime, timedelta
from types import TracebackType
from typing import Self

from backgammon_engine import Dice, DieFace, Side, pip_count
from backgammon_server.application.catalogue import (
    DIFFICULTIES,
    BotRating,
    CatalogueBot,
    RatingsRun,
)
from backgammon_server.application.chances import (
    AnalysisPosition,
    PositionAnalysis,
    SideChances,
)
from backgammon_server.application.ids import (
    BotTokenId,
    CmdId,
    MatchId,
    SessionId,
    UserId,
)
from backgammon_server.application.matches import RecordedEvent
from backgammon_server.application.ports import (
    BotTokenRepository,
    MatchRepository,
    SessionRepository,
    UnitOfWork,
    UnitOfWorkFactory,
    UserRepository,
)


class FakeCatalogue:
    """The catalogue of the tests: the bots it is given, weakest first.

    :param bot_ids: The ids of the bots, in order; each is named after its id.
    :param unavailable: The ids that cannot play now.
    :param ratings: The rating of each bot that has one.
    :param run: The rating run behind the ratings; none by default.
    :param metered: The ids of the bots whose plays are paid calls, like Claude's: they
        offer the three difficulties, ``medium`` by default (BG-65), and comment.
    :param analysing: The ids of the bots that say the network's numbers (BG-69).
    """

    def __init__(
        self,
        *bot_ids: UserId,
        unavailable: Collection[UserId] = (),
        ratings: dict[UserId, BotRating] | None = None,
        run: RatingsRun | None = None,
        metered: Collection[UserId] = (),
        analysing: Collection[UserId] = (),
    ) -> None:
        self._run = run
        self._bots = tuple(
            CatalogueBot(
                id=bot_id,
                display_name=f"Bot {bot_id}",
                summary="A bot of the tests.",
                rung=rung,
                available=bot_id not in unavailable,
                rating=(ratings or {}).get(bot_id),
                difficulties=DIFFICULTIES if bot_id in metered else (),
                default_difficulty="medium" if bot_id in metered else None,
                metered=bot_id in metered,
                commentary=(
                    "comment"
                    if bot_id in metered
                    else "analysis"
                    if bot_id in analysing
                    else "none"
                ),
            )
            for rung, bot_id in enumerate(bot_ids, start=1)
        )

    async def bots(self) -> tuple[CatalogueBot, ...]:
        """Return the bots, weakest first."""
        return self._bots

    async def find(self, bot_id: UserId) -> CatalogueBot | None:
        """Return the bot with this id, or ``None``."""
        return next((bot for bot in self._bots if bot.id == bot_id), None)

    async def ratings_run(self) -> RatingsRun | None:
        """Return the rating run behind the ratings, if any."""
        return self._run


type Journal = list[str]
"""What happened, in order, written down by the fakes that share it."""


class ScriptedDice:
    """A dice source that hands out the rolls it was given, in order.

    :param rolls: The rolls, each as its two faces.
    :param journal: Where to write ``draw`` for each roll, if given.
    """

    def __init__(
        self, *rolls: tuple[DieFace, DieFace], journal: Journal | None = None
    ) -> None:
        self._rolls: Iterator[Dice] = iter([Dice(*roll) for roll in rolls])
        self._journal = journal
        self.drawn: list[Dice] = []

    def roll(self) -> Dice:
        """Return the next roll.

        :raises AssertionError: If every roll has been handed out.
        """
        dice = next(self._rolls, None)
        assert dice is not None, "the scripted dice ran out of rolls"
        if self._journal is not None:
            self._journal.append("draw")
        self.drawn.append(dice)
        return dice


class ManualClock:
    """A clock that shows the time it is set to, until a test moves it.

    :param start: The time it starts at.
    """

    def __init__(self, start: datetime) -> None:
        self._now = start

    def now(self) -> datetime:
        """Return the time it shows."""
        return self._now

    def advance(self, delta: timedelta) -> None:
        """Move the clock forward.

        :param delta: How far.
        """
        self._now += delta


class CountingIds:
    """An id source that counts: ``user-1``, ``match-1``, ``session-1``, ``command-1``
    and so on; the harness names its own commands ``cmd-1``, so they never clash."""

    def __init__(self) -> None:
        self._counts: dict[str, int] = {}

    def new_user_id(self) -> UserId:
        """Return the next user id."""
        return UserId(self._next("user"))

    def new_match_id(self) -> MatchId:
        """Return the next match id."""
        return MatchId(self._next("match"))

    def new_session_id(self) -> SessionId:
        """Return the next session id."""
        return SessionId(self._next("session"))

    def new_bot_token_id(self) -> BotTokenId:
        """Return the next bot token id."""
        return BotTokenId(self._next("token"))

    def new_cmd_id(self) -> CmdId:
        """Return the next command id."""
        return CmdId(self._next("command"))

    def _next(self, kind: str) -> str:
        self._counts[kind] = self._counts.get(kind, 0) + 1
        return f"{kind}-{self._counts[kind]}"


class RecordingPublisher:
    """An event publisher that writes down what it publishes.

    Given the unit of work factory of the database the use cases write to, it also
    checks, at each publication, that the events it receives are already committed.

    :param unit_of_work: The database's unit of work factory, to read what is
        committed.
    :param journal: Where to write ``publish`` for each publication, if given.
    """

    def __init__(
        self,
        unit_of_work: UnitOfWorkFactory | None = None,
        *,
        journal: Journal | None = None,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._journal = journal
        self.published: list[tuple[MatchId, tuple[RecordedEvent, ...]]] = []
        self.committed_when_published: list[bool] = []

    async def publish(self, match_id: MatchId, events: Sequence[RecordedEvent]) -> None:
        """Write the publication down, and whether its events were committed."""
        if self._journal is not None:
            self._journal.append("publish")
        self.published.append((match_id, tuple(events)))
        if self._unit_of_work is not None:
            async with self._unit_of_work() as uow:
                log = await uow.matches.events(match_id)
            self.committed_when_published.append(set(events) <= set(log))

    def events_of(self, match_id: MatchId) -> list[RecordedEvent]:
        """Return every event published for ``match_id``, in order."""
        return [
            event
            for published_id, events in self.published
            if published_id == match_id
            for event in events
        ]


class WrappedUnitOfWork:
    """A unit of work that delegates to another, and runs a hook before its commit.

    :param inner: The real unit of work.
    :param before_commit: Awaited before each commit is attempted.
    :param after_commit: Called after each commit succeeds.
    """

    def __init__(
        self,
        inner: UnitOfWork,
        *,
        before_commit: Callable[[], Awaitable[None]],
        after_commit: Callable[[], None],
    ) -> None:
        self._inner = inner
        self._before_commit = before_commit
        self._after_commit = after_commit

    @property
    def matches(self) -> MatchRepository:
        """The inner unit of work's matches."""
        return self._inner.matches

    @property
    def users(self) -> UserRepository:
        """The inner unit of work's users."""
        return self._inner.users

    @property
    def sessions(self) -> SessionRepository:
        """The inner unit of work's sessions."""
        return self._inner.sessions

    @property
    def bot_tokens(self) -> BotTokenRepository:
        """The inner unit of work's bot tokens."""
        return self._inner.bot_tokens

    async def commit(self) -> None:
        """Run the hook, then commit the inner unit of work."""
        await self._before_commit()
        await self._inner.commit()
        self._after_commit()

    async def rollback(self) -> None:
        """Roll the inner unit of work back."""
        await self._inner.rollback()

    async def __aenter__(self) -> Self:
        """Enter the inner unit of work."""
        await self._inner.__aenter__()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Leave the inner unit of work."""
        await self._inner.__aexit__(exc_type, exc, traceback)


class JournalingUnitOfWork:
    """A unit of work factory that writes ``commit`` in a journal after each commit.

    :param inner: The real factory.
    :param journal: The journal.
    """

    def __init__(self, inner: UnitOfWorkFactory, journal: Journal) -> None:
        self._inner = inner
        self._journal = journal

    def __call__(self) -> UnitOfWork:
        """Open a unit of work that journals its commits."""
        return WrappedUnitOfWork(
            self._inner(),
            before_commit=_nothing,
            after_commit=lambda: self._journal.append("commit"),
        )


class RivalledUnitOfWork:
    """A unit of work factory whose next commits can lose a race to a rival writer.

    Once :meth:`race` arms it, each of the next commits first awaits the rival, which
    commits something of its own to the same database, as a second writer would; or
    fails, as a database that goes away would.

    :param inner: The real factory.
    """

    def __init__(self, inner: UnitOfWorkFactory) -> None:
        self._inner = inner
        self._rival: Callable[[], Awaitable[None]] = _nothing
        self._times = 0

    def race(self, rival: Callable[[], Awaitable[None]], *, times: int = 1) -> None:
        """Make the next ``times`` commits wait for ``rival`` first.

        :param rival: The rival's write; it must commit through another factory.
        :param times: How many commits the rival goes first.
        """
        self._rival = rival
        self._times = times

    def __call__(self) -> UnitOfWork:
        """Open a unit of work whose commit may meet the rival first."""
        return WrappedUnitOfWork(
            self._inner(), before_commit=self._race, after_commit=_ignore
        )

    async def _race(self) -> None:
        if self._times > 0:
            self._times -= 1
            await self._rival()


async def _nothing() -> None:
    """Do nothing before a commit."""


def _ignore() -> None:
    """Do nothing after a commit."""


class RecordingAnalyser:
    """A fake position analyser that records its calls, or cannot answer.

    Its chances follow from the race: the side that is ahead in the pip count is the
    favourite, so different positions get different, plausible answers, and the same
    position always gets the same one.

    :param answers: Whether it answers; when false, every call gives ``None``, as an
        analyser without a model does.
    """

    def __init__(self, *, answers: bool = True) -> None:
        self._answers = answers
        self.calls: list[tuple[AnalysisPosition, ...]] = []

    async def analyse(
        self, positions: Sequence[AnalysisPosition]
    ) -> tuple[PositionAnalysis, ...] | None:
        """Record the batch, and answer each position, if it answers at all."""
        self.calls.append(tuple(positions))
        if not self._answers:
            return None
        return tuple(self.chances(position) for position in positions)

    @staticmethod
    def chances(position: AnalysisPosition) -> PositionAnalysis:
        """Return the answer for ``position``: a win from 0.25 to 0.75 by the race."""
        side = position.on_roll
        lead = pip_count(position.board, side.opponent) - pip_count(
            position.board, side
        )
        win = 0.5 + max(-0.25, min(0.25, lead / 400))
        mine = SideChances(
            win=win, gammon=win / 4, backgammon=win / 40, equity=lead / 100
        )
        theirs = SideChances(
            win=1 - win,
            gammon=(1 - win) / 4,
            backgammon=(1 - win) / 40,
            equity=-lead / 100,
        )
        if side is Side.WHITE:
            return PositionAnalysis(white=mine, black=theirs)
        return PositionAnalysis(white=theirs, black=mine)
