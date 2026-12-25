"""Use case: the operator sets up a match between two bots (BG-60, ADR-010).

People are never matched with outside bots, and outside bots never challenge each other:
two bots meet only because the operator, who runs the server, said so. This use case is
the operator's: it takes no principal, and the composition root wires it into the
server's command line (``backgammon-bots match``) and into no route, as BG-49's are.

The match is between two bots: an outside bot and a built-in one, or two outside bots.
It is recorded as every match is, between games, and nothing is published: the command
is another process than the server, whose bus has no listeners here. The server builds
the match's session when one of the bots asks for its decisions or its matches, as it
does after a restart; a match between two outside bots has no agent, so the startup
sweeper leaves it waiting for both to connect (BG-36).

The operator's mistakes are refused with a message, and nothing is stored: an id that
is no bot, the same bot twice, two built-in bots (they play each other in the arena),
and an outside bot that is retired, which holds tokens that the operator revoked all.
"""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Final

from backgammon_engine import MatchSettings
from backgammon_server.application.bot_tokens import BotToken
from backgammon_server.application.errors import (
    BotNotFoundError,
    BotRetiredError,
    InvalidBotMatchError,
)
from backgammon_server.application.identity import User, UserKind
from backgammon_server.application.ids import UserId
from backgammon_server.application.matches import MatchSnapshot, Player
from backgammon_server.application.ports import (
    Clock,
    IdSource,
    UnitOfWork,
    UnitOfWorkFactory,
)
from backgammon_server.application.start_match import record_new_match

__all__ = ["MAX_MATCH_LENGTH", "OperatorMatch", "SetUpBotMatch"]

MAX_MATCH_LENGTH: Final = 64
"""The longest match to points that the operator may set up: the wire's bound, so that
every match a bot lists is one the protocol can write (BG-19, BG-60)."""

_NOT_A_BOT: Final = "no bot has this id: see the bots with `backgammon-bots list`"


@dataclass(frozen=True, slots=True, kw_only=True)
class OperatorMatch:
    """A match the operator set up.

    :param snapshot: The new match: version 1, between games, with both players.
    :param outside: The outside bots among its players, White's first: the ones that
        connect from outside the server, and the ones the operator has to start.
    :param tokenless: The outside bots that hold no token yet, so that none can connect
        until the operator issues one; White's first.
    """

    snapshot: MatchSnapshot
    outside: tuple[Player, ...]
    tokenless: tuple[Player, ...]


class SetUpBotMatch:
    """Record a match between two bots, as the operator asks.

    :param unit_of_work: Opens the unit of work.
    :param clock: Gives the creation time.
    :param ids: Gives the match's id.
    :param built_in: The ids of the built-in bots, which decide in the server and hold
        no token.
    """

    __slots__ = ("_built_in", "_clock", "_ids", "_unit_of_work")

    def __init__(
        self,
        *,
        unit_of_work: UnitOfWorkFactory,
        clock: Clock,
        ids: IdSource,
        built_in: Collection[UserId],
    ) -> None:
        """Keep the ports and the built-in bots' ids."""
        self._unit_of_work = unit_of_work
        self._clock = clock
        self._ids = ids
        self._built_in = frozenset(built_in)

    async def execute(
        self, white: UserId, black: UserId, settings: MatchSettings
    ) -> OperatorMatch:
        """Set up the match and commit it.

        Colours only label the sides: the opening roll decides who moves first.

        :param white: The bot that plays White.
        :param black: The bot that plays Black.
        :param settings: How the match is played.
        :return: The new match, and the outside bots that hold no token yet.
        :raises InvalidBotMatchError: If the two are the same bot, both are built-in, or
            the match is to more than :data:`MAX_MATCH_LENGTH` points.
        :raises BotNotFoundError: If an id names no user, or a user that is no bot.
        :raises BotRetiredError: If an outside bot's tokens are all revoked.
        """
        if white == black:
            msg = "a bot does not play itself: name two different bots"
            raise InvalidBotMatchError(msg)
        if settings.length is not None and settings.length > MAX_MATCH_LENGTH:
            msg = f"a match is played to at most {MAX_MATCH_LENGTH} points"
            raise InvalidBotMatchError(msg)
        async with self._unit_of_work() as uow:
            bots = (await self._bot(uow, white), await self._bot(uow, black))
            outside = tuple(bot for bot in bots if bot.id not in self._built_in)
            if not outside:
                msg = (
                    "both are built-in bots, which play each other in the arena "
                    "(`backgammon-arena`), not here: set up a match for an outside bot"
                )
                raise InvalidBotMatchError(msg)
            tokens = await uow.bot_tokens.all()
            tokenless = tuple(
                Player.of(bot) for bot in outside if _tokens_of(bot, tokens) == ()
            )
            for bot in outside:
                _require_not_retired(bot, _tokens_of(bot, tokens))
            snapshot, _ = await record_new_match(
                uow,
                match_id=self._ids.new_match_id(),
                settings=settings,
                white=Player.of(bots[0]),
                black=Player.of(bots[1]),
                now=self._clock.now(),
            )
            await uow.commit()
        return OperatorMatch(
            snapshot=snapshot,
            outside=tuple(Player.of(bot) for bot in outside),
            tokenless=tokenless,
        )

    async def _bot(self, uow: UnitOfWork, bot_id: UserId) -> User:
        """Return the bot with ``bot_id``.

        :raises BotNotFoundError: If no user of kind bot has the id.
        """
        bot = await uow.users.get(bot_id)
        if bot is None or bot.kind is not UserKind.BOT:
            raise BotNotFoundError(_NOT_A_BOT)
        return bot


def _tokens_of(bot: User, tokens: tuple[BotToken, ...]) -> tuple[BotToken, ...]:
    """Return the tokens of ``bot``."""
    return tuple(token for token in tokens if token.bot_id == bot.id)


def _require_not_retired(bot: User, tokens: tuple[BotToken, ...]) -> None:
    """Check that ``bot`` is not retired: it has no token, or a live one.

    :raises BotRetiredError: If it holds tokens and every one is revoked.
    """
    if tokens and all(token.is_revoked for token in tokens):
        msg = (
            f'every token of "{bot.display_name}" ({bot.id}) is revoked: the bot is '
            f"retired; issue it a new token with `backgammon-bots issue {bot.id}`, or "
            "set up a match for another bot"
        )
        raise BotRetiredError(msg)
