"""The catalogue of built-in bots: who a match can be played against (spec BG-63, M001).

``GET /api/v1/bots`` answers :class:`BotCatalogue`: the bots that play inside the
server, weakest first, each a :class:`CatalogueBot` with its place on the ladder
(``rung``), whether it can play now (``available``) and, when the offline ratings
report has an entry for it, its :class:`BotRating`. A bot's ``id`` is what a request
names as its opponent (``POST /api/v1/matches`` and ``POST /api/v1/bot/matches``). A
bot with levels, such as Claude (spec BG-65), lists the difficulties a match may choose
and its default one; a Claude bot is listed only while the operator's guards let it
play.

Ratings are computed offline from seeded round-robins of matches to points with the
cube (ADR-011) and are relative: they say how bots compare, not how strong any of them
is, and they rest on the run that :class:`RatingsRun` sizes. The ladder's order is the
fixed one of the measured ladder: ratings are shown, not sorted by (spec BG-63, Q002).
People and money games are never rated.
"""

from datetime import date
from typing import Final, Self

from pydantic import Field, model_validator

from backgammon_protocol.base import WireModel
from backgammon_protocol.commentary import BotCommentary
from backgammon_protocol.vocabulary import Difficulty, Identifier

__all__ = [
    "MAX_BOT_NAME_LENGTH",
    "MAX_BOT_SUMMARY_LENGTH",
    "BotCatalogue",
    "BotRating",
    "CatalogueBot",
    "PubEvalRecord",
    "RatingsRun",
]

MAX_BOT_NAME_LENGTH: Final = 64
"""The longest display name of a catalogue bot."""

MAX_BOT_SUMMARY_LENGTH: Final = 300
"""The longest one-line summary of a catalogue bot."""


class PubEvalRecord(WireModel):
    """A bot's results against PubEval in single money games without the cube."""

    games: int = Field(ge=1)
    """The duplicate-dice games the figures come from."""

    points_per_game: float = Field(allow_inf_nan=False)
    """The bot's points per game against PubEval."""

    low: float = Field(allow_inf_nan=False)
    """The lower end of the 95% interval of ``points_per_game``."""

    high: float = Field(allow_inf_nan=False)
    """The upper end of the 95% interval of ``points_per_game``."""

    @model_validator(mode="after")
    def _interval_holds_the_estimate(self) -> Self:
        """Refuse an interval that does not hold the points per game it bounds."""
        if not self.low <= self.points_per_game <= self.high:
            msg = (
                f"the interval {self.low} to {self.high} must hold the points per "
                f"game, {self.points_per_game}"
            )
            raise ValueError(msg)
        return self


class BotRating(WireModel):
    """A bot's entry in the offline ratings report: its rating and its record."""

    fibs_rating: float = Field(allow_inf_nan=False)
    """The bot's FIBS rating, relative to the other bots of the report, which start
    at 1500."""

    matches_played: int = Field(ge=0)
    """The rated matches behind the rating, in every run."""

    matches_won: int = Field(ge=0)
    """The matches among them the bot won."""

    vs_pubeval: PubEvalRecord | None
    """The bot's results against PubEval; ``null`` for PubEval itself, which is the
    yardstick, and for a bot never measured against it."""

    @model_validator(mode="after")
    def _wins_are_among_the_matches(self) -> Self:
        """Refuse more wins than matches."""
        if self.matches_won > self.matches_played:
            msg = (
                f"{self.matches_won} wins are more than the {self.matches_played} "
                "matches played"
            )
            raise ValueError(msg)
        return self


class RatingsRun(WireModel):
    """The rating run behind the ratings: its date and its size.

    A page says how much the ratings rest on with it.
    """

    as_of: date
    """The date of the report's last rating run."""

    match_length: int = Field(ge=1)
    """The points each rated match was played to."""

    matches: int = Field(ge=1)
    """The matches the run rated, over all pairs of bots."""

    matches_per_pair: int = Field(ge=1)
    """The matches each pair of bots was to play."""

    cube: bool
    """Whether the rated matches were played with the doubling cube."""


class CatalogueBot(WireModel):
    """A built-in bot, as a client shows it before a match."""

    id: Identifier
    """The bot's user id, such as ``bot-td-1ply``: what a request names as its
    opponent."""

    display_name: str = Field(min_length=1, max_length=MAX_BOT_NAME_LENGTH)
    """The name players see, which also names the bot's seat in its matches."""

    summary: str = Field(min_length=1, max_length=MAX_BOT_SUMMARY_LENGTH)
    """One line about how the bot plays."""

    rung: int = Field(ge=1)
    """The bot's place on the ladder, from 1, the weakest; the list is in this order."""

    available: bool
    """Whether a match can be started against the bot now; a request for a bot that is
    not available is refused with ``BOT_UNAVAILABLE``."""

    rating: BotRating | None
    """The bot's entry in the ratings report; ``null`` when the report has none, or no
    report could be read. A bot with no rating keeps its place on the ladder."""

    difficulties: tuple[Difficulty, ...]
    """The difficulties a match may choose for the bot, the easiest first, sent as the
    request's ``difficulty``; empty for a bot without levels."""

    default_difficulty: Difficulty | None
    """The difficulty the bot plays at when the request chooses none; ``null`` for a bot
    without levels."""

    commentary: BotCommentary
    """How the bot talks about its plays (spec BG-69): ``comment`` (a line on why it
    played, such as Claude), ``analysis`` (its own numbers after each play, such as the
    network bots) or ``none`` (it says nothing). A client tells a guest that a bot does
    not comment from this, never from the bot's id."""


class BotCatalogue(WireModel):
    """The built-in bots, in order of strength: what ``GET /api/v1/bots`` answers."""

    bots: tuple[CatalogueBot, ...]
    """The bots, weakest first, in the order of their ``rung``. A bot listed only while
    it can play, such as a Claude bot, is absent while it cannot, and the others keep
    their rungs."""

    ratings_run: RatingsRun | None
    """The run the ratings come from; ``null`` when no report could be read, and then
    every ``rating`` is ``null`` too."""
