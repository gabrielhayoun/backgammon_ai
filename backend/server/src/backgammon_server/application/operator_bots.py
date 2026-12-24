"""The operator's use cases: register outside bots, issue and revoke their tokens.

The operator is whoever runs the server (ADR-010). These use cases take no principal
because nobody who reaches the server over the network may call them: the composition
root wires them into the server's command line, and into no route (BG-49).

- :class:`RegisterBot`: a user of kind bot, owned by nobody;
- :class:`IssueBotToken`: a Bearer token for a bot, whose secret comes back once;
- :class:`ListBots`: every bot with its tokens, for the operator's listing;
- :class:`RevokeBotToken`: a token, by its display prefix, from that moment on.

What a presented token is worth is the business of
:class:`~backgammon_server.application.verify_bot_token.VerifyBotToken`.
"""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Final

from backgammon_server.application.bot_tokens import BotToken, IssuedToken
from backgammon_server.application.errors import (
    BotNotFoundError,
    BotTokenNotFoundError,
    InvalidBotNameError,
)
from backgammon_server.application.identity import Role, User, UserKind
from backgammon_server.application.ids import UserId
from backgammon_server.application.ports import (
    Clock,
    IdSource,
    TokenSource,
    UnitOfWorkFactory,
)

__all__ = [
    "MAX_NAME_LENGTH",
    "BotEntry",
    "IssueBotToken",
    "ListBots",
    "RegisterBot",
    "RevokeBotToken",
]

MAX_NAME_LENGTH: Final = 64
"""The longest name of a bot, or label of a token: the wire's display-name bound."""


@dataclass(frozen=True, slots=True, kw_only=True)
class BotEntry:
    """A bot and its tokens, as the operator's listing shows them.

    :param bot: The bot's user.
    :param tokens: Its tokens, revoked ones included, oldest first.
    :param built_in: Whether the server seeds the bot and plays it itself; a built-in
        bot holds no token.
    """

    bot: User
    tokens: tuple[BotToken, ...]
    built_in: bool


class RegisterBot:
    """Register an outside bot: a user of kind bot, owned by nobody.

    :param unit_of_work: Opens the unit of work.
    :param clock: Gives the creation time.
    :param ids: Gives the user's id.
    """

    __slots__ = ("_clock", "_ids", "_unit_of_work")

    def __init__(
        self, *, unit_of_work: UnitOfWorkFactory, clock: Clock, ids: IdSource
    ) -> None:
        """Keep the ports."""
        self._unit_of_work = unit_of_work
        self._clock = clock
        self._ids = ids

    async def execute(self, display_name: str) -> User:
        """Create the bot and commit it.

        :param display_name: The name other players see; names are not unique.
        :return: The new user.
        :raises InvalidBotNameError: If the name, once stripped, is empty, longer than
            :data:`MAX_NAME_LENGTH` or not printable.
        """
        name = _clean(display_name, "a bot's name")
        if name is None:
            msg = "a bot's name is empty: give it a name other players will see"
            raise InvalidBotNameError(msg)
        bot = User(
            id=self._ids.new_user_id(),
            kind=UserKind.BOT,
            display_name=name,
            roles=frozenset({Role.PLAYER}),
            created_at=self._clock.now(),
        )
        async with self._unit_of_work() as uow:
            await uow.users.add(bot)
            await uow.commit()
        return bot


class IssueBotToken:
    """Issue a Bearer token for an outside bot.

    :param unit_of_work: Opens the unit of work.
    :param clock: Gives the creation time.
    :param ids: Gives the token's id.
    :param tokens: Makes the token.
    :param built_in: The ids of the built-in bots, which hold no token.
    """

    __slots__ = ("_built_in", "_clock", "_ids", "_tokens", "_unit_of_work")

    def __init__(
        self,
        *,
        unit_of_work: UnitOfWorkFactory,
        clock: Clock,
        ids: IdSource,
        tokens: TokenSource,
        built_in: Collection[UserId],
    ) -> None:
        """Keep the ports and the built-in bots' ids."""
        self._unit_of_work = unit_of_work
        self._clock = clock
        self._ids = ids
        self._tokens = tokens
        self._built_in = frozenset(built_in)

    async def execute(self, bot_id: UserId, *, label: str | None = None) -> IssuedToken:
        """Make a token for the bot, store its hash, and hand back the secret.

        The secret is in the result and nowhere else: the operator copies it now.

        :param bot_id: The bot's user id.
        :param label: What to call the token, such as ``laptop``; none if blank.
        :return: The stored token and its secret.
        :raises InvalidBotNameError: If the label is longer than
            :data:`MAX_NAME_LENGTH` or not printable.
        :raises BotNotFoundError: If no user of kind bot has the id, or the bot is a
            built-in one.
        :raises DuplicateIdError: If the new token's display prefix is taken, which a
            second try cures.
        """
        clean_label = _clean(label or "", "a token's label")
        if bot_id in self._built_in:
            msg = (
                f"{bot_id} is a built-in bot: it plays inside the server and "
                "holds no token"
            )
            raise BotNotFoundError(msg)
        new = self._tokens.new_token()
        token = BotToken(
            id=self._ids.new_bot_token_id(),
            bot_id=bot_id,
            label=clean_label,
            prefix=new.prefix,
            token_hash=new.token_hash,
            created_at=self._clock.now(),
        )
        async with self._unit_of_work() as uow:
            bot = await uow.users.get(bot_id)
            if bot is None or bot.kind is not UserKind.BOT:
                msg = "no bot has this id: see the bots with `backgammon-bots list`"
                raise BotNotFoundError(msg)
            await uow.bot_tokens.add(token)
            await uow.commit()
        return IssuedToken(token=token, secret=new.secret)


class ListBots:
    """List every bot with its tokens.

    :param unit_of_work: Opens the unit of work.
    :param built_in: The ids of the built-in bots, which the listing marks.
    """

    __slots__ = ("_built_in", "_unit_of_work")

    def __init__(
        self, *, unit_of_work: UnitOfWorkFactory, built_in: Collection[UserId]
    ) -> None:
        """Keep the port and the built-in bots' ids."""
        self._unit_of_work = unit_of_work
        self._built_in = frozenset(built_in)

    async def execute(self) -> tuple[BotEntry, ...]:
        """Return the bots, oldest first, each with its tokens, oldest first."""
        async with self._unit_of_work() as uow:
            bots = await uow.users.bots()
            tokens = await uow.bot_tokens.all()
        return tuple(
            BotEntry(
                bot=bot,
                tokens=tuple(token for token in tokens if token.bot_id == bot.id),
                built_in=bot.id in self._built_in,
            )
            for bot in bots
        )


class RevokeBotToken:
    """Revoke a token by its display prefix; the verifier refuses it from then on.

    :param unit_of_work: Opens the unit of work.
    :param clock: Gives the revocation time.
    """

    __slots__ = ("_clock", "_unit_of_work")

    def __init__(self, *, unit_of_work: UnitOfWorkFactory, clock: Clock) -> None:
        """Keep the ports."""
        self._unit_of_work = unit_of_work
        self._clock = clock

    async def execute(self, prefix: str) -> BotToken:
        """Revoke the token, unless it is revoked already, and commit.

        :param prefix: The token's display prefix, exactly as the listing shows it.
        :return: The token as revoked; one that was revoked before keeps its first
            revocation time.
        :raises BotTokenNotFoundError: If no token has this prefix. The message never
            repeats what was given: it may be a whole token.
        """
        async with self._unit_of_work() as uow:
            token = await uow.bot_tokens.by_prefix(prefix)
            if token is None:
                msg = "no bot token has this prefix: copy it from the listing"
                raise BotTokenNotFoundError(msg)
            if token.is_revoked:
                return token
            now = self._clock.now()
            await uow.bot_tokens.revoke(token.id, at=now)
            await uow.commit()
        return token.with_revocation(now)


def _clean(text: str, what: str) -> str | None:
    """Strip ``text`` and check it; ``None`` if nothing is left.

    :raises InvalidBotNameError: If it is too long or not printable.
    """
    stripped = text.strip()
    if len(stripped) > MAX_NAME_LENGTH:
        msg = f"{what} has at most {MAX_NAME_LENGTH} characters, not {len(stripped)}"
        raise InvalidBotNameError(msg)
    if not stripped.isprintable():
        msg = f"{what} may hold printable characters only"
        raise InvalidBotNameError(msg)
    return stripped or None
