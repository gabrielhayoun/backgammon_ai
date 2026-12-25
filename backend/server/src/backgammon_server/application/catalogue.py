"""The catalogue of built-in bots: who a match can be played against (spec BG-63).

Built-in bots decide inside the server, each through an agent in the shared process
pool (ADR-012). The :class:`Catalogue` port says which exist, in order of strength, with
the rating of each from the offline ratings report when it has one, and whether each can
play now. The infrastructure implements it from ``backgammon_ai``
(:mod:`backgammon_server.infrastructure.catalogue`).

A use case turns a bot id into a seat's bot only through :func:`seat_of`, which knows
nothing about who sits opposite: a guest's match, an outside bot's match and, later, a
match between two catalogue bots (BG-67) seat their bots the same way.

:class:`SeatOptions` is what a match may choose about a bot's seat. The ladder bots have
no such choice, and the catalogue's seat factories ignore the options; Claude's
difficulty is the first (BG-65).
"""

from dataclasses import dataclass
from datetime import date
from typing import Literal, Protocol

from backgammon_server.application.errors import BotNotFoundError, BotUnavailableError
from backgammon_server.application.ids import UserId

__all__ = [
    "BotRating",
    "Catalogue",
    "CatalogueBot",
    "CatalogueListing",
    "Difficulty",
    "ListBotCatalogue",
    "PubEvalRecord",
    "RatingsRun",
    "SeatOptions",
    "seat_of",
]

type Difficulty = Literal["easy", "medium", "hard"]
"""How hard a bot that has levels plays: the effort Claude's calls take (BG-65)."""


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
    """

    id: UserId
    display_name: str
    summary: str
    rung: int
    available: bool
    rating: BotRating | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SeatOptions:
    """What a match may choose about a bot's seat.

    :param difficulty: How hard a bot with levels plays; ignored by the others.
    """

    difficulty: Difficulty | None = None


class Catalogue(Protocol):
    """The built-in bots, in order of strength.

    Both methods are async: whether a bot is available may depend on the store or on
    the operator's settings (BG-65).
    """

    async def bots(self) -> tuple[CatalogueBot, ...]:
        """Return every bot of the catalogue, weakest first, as it stands now."""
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
