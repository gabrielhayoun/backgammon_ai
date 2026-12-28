"""The catalogue of built-in bots: who a match can be played against (spec BG-63).

Built-in bots decide inside the server, each through an agent in the shared process
pool (ADR-012). The :class:`Catalogue` port says which exist, in order of strength, with
the rating of each from the offline ratings report when it has one, and whether each can
play now. The infrastructure implements it from ``backgammon_ai``
(:mod:`backgammon_server.infrastructure.catalogue`).

A use case turns a bot id into a seat's bot only through :func:`seat_of`, which knows
nothing about who sits opposite: a guest's match, an outside bot's match and, later, a
match between two catalogue bots (BG-67) seat their bots the same way.

:class:`SeatOptions` is what a seat's agent is built with: the match it plays in, and
what the match chose about it. The ladder bots have no such choice, and their seat
factories ignore the options; the paid bots read the difficulty, and name the match in
the record of each call (BG-65, BG-84). A paid bot is *metered*: each of its plays is a
paid call, under the operator's guards, and a player has one such match in progress at
most.

:class:`BotSeating` is how the match sessions get the agent of each bot's seat, built
for its match; :class:`FixedSeating` gives every match the same agents, from a mapping.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType
from typing import Final, Literal, Protocol

from backgammon_ai.agent import Agent
from backgammon_server.application.errors import BotNotFoundError, BotUnavailableError
from backgammon_server.application.ids import MatchId, UserId

__all__ = [
    "DIFFICULTIES",
    "BotCommentary",
    "BotRating",
    "BotSeating",
    "Catalogue",
    "CatalogueBot",
    "CatalogueListing",
    "Difficulty",
    "FixedSeating",
    "ListBotCatalogue",
    "PubEvalRecord",
    "RatingsRun",
    "SeatOptions",
    "seat_of",
]

type Difficulty = Literal["easy", "medium", "hard"]
"""How hard a bot that has levels plays: the effort Claude's calls take (BG-65)."""

type BotCommentary = Literal["none", "comment", "analysis"]
"""How a bot talks about its plays (BG-69): ``comment`` says in a line why it played
(Claude), ``analysis`` says its own numbers after each play (the network bots), ``none``
says nothing. It is what the catalogue tells clients, who must not know the bots by
their ids."""

DIFFICULTIES: Final[tuple[Difficulty, ...]] = ("easy", "medium", "hard")
"""Every difficulty, the easiest first."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PubEvalRecord:
    """A bot's results against PubEval in single money games without the cube.

    :param games: The duplicate-dice games the figures come from.
    :param points_per_game: The bot's points per game.
    :param low: The lower end of the 95% interval of ``points_per_game``.
    :param high: The upper end of that interval.
    """

    games: int
    points_per_game: float
    low: float
    high: float


@dataclass(frozen=True, slots=True, kw_only=True)
class BotRating:
    """A bot's entry in the offline ratings report.

    :param fibs_rating: Its FIBS rating, relative to the other bots of the report.
    :param matches_played: The rated matches behind the rating, in every run.
    :param matches_won: The matches among them it won.
    :param vs_pubeval: Its results against PubEval; ``None`` for PubEval itself, the
        yardstick, and for a bot never measured against it.
    """

    fibs_rating: float
    matches_played: int
    matches_won: int
    vs_pubeval: PubEvalRecord | None


@dataclass(frozen=True, slots=True, kw_only=True)
class RatingsRun:
    """The rating run behind the ratings: its date and its size.

    :param as_of: The date of the report's last run.
    :param match_length: The points each rated match was played to.
    :param matches: The matches the run rated, over all pairs of bots.
    :param matches_per_pair: The matches each pair of bots was to play.
    :param cube: Whether the rated matches were played with the doubling cube.
    """

    as_of: date
    match_length: int
    matches: int
    matches_per_pair: int
    cube: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogueBot:
    """A built-in bot as the catalogue lists it.

    :param id: The bot's user id.
    :param display_name: The name players see.
    :param summary: One line about how it plays.
    :param rung: Its place in the list, from 1, the weakest.
    :param available: Whether a match can be started against it now.
    :param rating: Its rating, or ``None`` when the report has no entry for it.
    :param difficulties: The difficulties a match may choose for it, the easiest first;
        none for a bot without levels.
    :param default_difficulty: The difficulty it plays at when a match chooses none;
        ``None`` for a bot without levels.
    :param metered: Whether each of its plays is a paid call, under the operator's
        guards.
    :param commentary: How it talks about its plays; ``none`` unless it says
        something with each of them.
    """

    id: UserId
    display_name: str
    summary: str
    rung: int
    available: bool
    rating: BotRating | None = None
    difficulties: tuple[Difficulty, ...] = ()
    default_difficulty: Difficulty | None = None
    metered: bool = False
    commentary: BotCommentary = "none"


@dataclass(frozen=True, slots=True, kw_only=True)
class SeatOptions:
    """What a bot's seat is built with: its match, and what the match chose about it.

    :param difficulty: How hard a bot with levels plays; ignored by the others, and the
        bot's default when ``None``.
    :param match_id: The match the seat plays in, which a metered bot's records name;
        ``None`` for an agent built for no match in particular.
    :param exhibition: Whether the match is an exhibition between two bots (BG-67),
        whose seats the arena's own seating builds, in its own pool and at its own pace.
    """

    difficulty: Difficulty | None = None
    match_id: MatchId | None = None
    exhibition: bool = False


class BotSeating(Protocol):
    """The agents of the bots that decide inside the server, built for each seat.

    The match sessions ask it once per seat of a bot when they build a match's session.
    """

    def bot_ids(self) -> tuple[UserId, ...]:
        """Return the bots whose seats the server plays, in a fixed order."""
        ...

    def agent(self, bot_id: UserId, options: SeatOptions) -> Agent | None:
        """Return the agent of a bot's seat, built with the seat's options.

        :param bot_id: The bot.
        :param options: The seat's match and what the match chose about it.
        :return: The agent; ``None`` for a bot without one, whose seat is a client's.
        """
        ...


class FixedSeating:
    """The same agent for every seat of a bot, whatever its match and options.

    :param agents: The agent of each bot that decides inside the server.
    """

    __slots__ = ("_agents",)

    def __init__(self, agents: Mapping[UserId, Agent]) -> None:
        """Keep a copy of the agents."""
        self._agents: Mapping[UserId, Agent] = MappingProxyType(dict(agents))

    def bot_ids(self) -> tuple[UserId, ...]:
        """Return the bots that have an agent, in the mapping's order."""
        return tuple(self._agents)

    def agent(self, bot_id: UserId, options: SeatOptions) -> Agent | None:
        """Return the bot's agent, the same for every seat.

        :param bot_id: The bot.
        :param options: Ignored: every seat of the bot gets the same agent.
        """
        del options
        return self._agents.get(bot_id)


class Catalogue(Protocol):
    """The built-in bots, in order of strength.

    Its methods are async: whether a bot is available may depend on the store or on
    the operator's settings (BG-65). A bot may be listed only while it is available, as
    the paid bots, Claude's and ChatGPT's, are; :meth:`find` finds it all the same.
    """

    async def bots(self) -> tuple[CatalogueBot, ...]:
        """Return the bots of the catalogue, weakest first, as they stand now."""
        ...

    async def find(self, bot_id: UserId) -> CatalogueBot | None:
        """Return the bot with this id as it stands now, or ``None`` if there is none.

        :param bot_id: The bot's user id.
        """
        ...

    async def ratings_run(self) -> RatingsRun | None:
        """Return the rating run the ratings come from, or ``None`` with no report."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogueListing:
    """The catalogue as a client reads it: the bots, and what their ratings rest on.

    :param bots: The bots, weakest first.
    :param ratings_run: The rating run behind their ratings; ``None`` when no report
        could be read, and then no bot has a rating.
    """

    bots: tuple[CatalogueBot, ...]
    ratings_run: RatingsRun | None


class ListBotCatalogue:
    """List the built-in bots in order of strength, for anyone who asks.

    :param catalogue: The built-in bots.
    """

    __slots__ = ("_catalogue",)

    def __init__(self, *, catalogue: Catalogue) -> None:
        """Keep the catalogue."""
        self._catalogue = catalogue

    async def execute(self) -> CatalogueListing:
        """Return the bots, weakest first, and the run behind their ratings.

        The catalogue holds nothing private, so nobody's identity is needed.
        """
        return CatalogueListing(
            bots=await self._catalogue.bots(),
            ratings_run=await self._catalogue.ratings_run(),
        )


async def seat_of(catalogue: Catalogue, bot_id: UserId) -> CatalogueBot:
    """Return the catalogue bot ``bot_id`` names, if a match may be started against it.

    :param catalogue: The built-in bots.
    :param bot_id: The id a request names as an opponent.
    :raises BotNotFoundError: If the catalogue has no such bot; the message lists the
        ids it has.
    :raises BotUnavailableError: If the bot exists but cannot play now.
    """
    bot = await catalogue.find(bot_id)
    if bot is None:
        known = ", ".join(listed.id for listed in await catalogue.bots())
        msg = (
            f"no built-in bot has id {bot_id}: a match is played against one of the "
            f"bots that decide in the server; the built-in bots are: {known}"
        )
        raise BotNotFoundError(msg)
    if not bot.available:
        msg = f"{bot.display_name} ({bot.id}) is not available now: choose another bot"
        raise BotUnavailableError(msg)
    return bot
