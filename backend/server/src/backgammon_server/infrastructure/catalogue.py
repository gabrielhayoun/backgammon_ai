"""The built-in bots: the ladder as seats, with ratings (spec BG-63).

A :class:`CatalogueEntry` is one bot as data: its user id, its name and summary, the
name the ratings report knows it by, a **seat factory** and an **availability check**.
:func:`ladder_entries` is the ladder of ``backgammon_ai``, weakest first, each bot's id
being ``bot-`` and the arena's name for it:

- ``random``: a random legal play;
- ``heuristic``: BG-32's evaluation, which doubles only in races;
- ``pubeval``: Tesauro's PubEval, which doubles only in races;
- ``heuristic-1ply``: the search, one roll ahead, on the heuristic evaluation;
- ``td-0ply``, ``td-1ply``: the champion network's greedy play, and one roll ahead;
- ``td-2ply``: the champion two rolls ahead, top 4, within a time budget.

:func:`variant_entries` are the bots of the committed TD variants (BG-88), beside the
ladder and after it, each under a key of its own, ``td-expert-80-1ply`` and the like:
:data:`VARIANT_BOTS` says which. The ladder's bots, keys, ratings and order do not
change; :func:`built_in_entries` is the two together.

Every seat is a :class:`~backgammon_ai.policy_agent.PolicyAgent` in the shared process
pool, with the deadline of :class:`BotTuning` and the heuristic fallback (ADR-012). The
TD seats are :class:`~backgammon_ai.td.ChampionPolicy` values: the pool's workers load
the network once each, as they start (spec BG-63, Q004). A bot whose champion cannot be
loaded is *unavailable*: listed, logged once, refused when asked for, and the server
runs.

:class:`BuiltInCatalogue` implements the application's
:class:`~backgammon_server.application.catalogue.Catalogue` over entries and the ratings
report. The composition root appends the Claude entries (BG-65): each offers
difficulties, is *metered* (its plays are paid calls) and is *hidden* while it is
unavailable, so the catalogue lists it only while the operator's guards let it play,
and still finds it, to refuse it as unavailable. :class:`CatalogueSeating` builds the
agent of each bot's seat, per match, from the entries' seat factories. The entries of
the network bots are marked ``analysed``: the composition root wraps their seats so that
they say their own chances after each play (BG-66,
:mod:`~backgammon_server.infrastructure.commentary`).
"""

import logging
import random
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final

from backgammon_ai.agent import Agent
from backgammon_ai.evaluators import HeuristicEvaluator
from backgammon_ai.model_names import (
    CHAMPION_NAME,
    MODELS_FOLDER,
    bot_name,
    display_name,
    model_folder,
)
from backgammon_ai.policies import HeuristicPolicy, PubEvalPolicy, RandomPolicy
from backgammon_ai.policy import Policy
from backgammon_ai.policy_agent import PolicyAgent
from backgammon_ai.pool import PolicyPool
from backgammon_ai.search import SearchPolicy
from backgammon_ai.td import (
    CHAMPION_FOLDER,
    DEADLINE_BUDGET,
    ChampionPolicy,
    ModelFileError,
    ModelPolicy,
    champion_evaluator,
)
from backgammon_server.application.catalogue import (
    BotCommentary,
    CatalogueBot,
    Difficulty,
    RatingsRun,
    SeatOptions,
)
from backgammon_server.application.identity import Role, User, UserKind
from backgammon_server.application.ids import UserId
from backgammon_server.application.logs import event
from backgammon_server.infrastructure.ratings import Ratings

__all__ = [
    "BOT_DEADLINE",
    "RANDOM_BOT_ID",
    "VARIANT_BOTS",
    "BotTuning",
    "BuiltInCatalogue",
    "CatalogueEntry",
    "CatalogueSeating",
    "ChampionCheck",
    "ModelCheck",
    "SeatFactory",
    "VariantBot",
    "built_in_entries",
    "ladder_entries",
    "policy_seat",
    "users_of",
    "variant_entries",
]

_LOGGER: Final = logging.getLogger(__name__)

RANDOM_BOT_ID: Final = UserId("bot-random")
"""The user id of the built-in Random bot, which the legacy ``random`` names."""

BOT_DEADLINE: Final = 5.0
"""Seconds a built-in bot may think in the process pool before its fallback decides.

A decision takes milliseconds once a worker runs; the first one also pays for a
worker's start, about 0.2 s and more under load (ADR-012)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class BotTuning:
    """How long the server's seats may think: settings with the benchmarks' defaults.

    :param deadline: Seconds a decision may take in the pool before the fallback
        decides.
    :param budget: Seconds a budgeted search (the 2-ply TD seat) may think: a margin
        below the deadline.
    """

    deadline: float = BOT_DEADLINE
    budget: float = DEADLINE_BUDGET


type SeatFactory = Callable[[PolicyPool, BotTuning, SeatOptions], Agent]
"""Builds the agent that decides for a bot's seat, thinking in the pool, with the
match's options for the seat."""

type Availability = Callable[[], Awaitable[bool]]
"""Tells whether a bot can play now."""


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogueEntry:
    """One built-in bot, as data.

    :param id: The bot's user id.
    :param display_name: The name players see.
    :param summary: One line about how it plays.
    :param rating_key: The name the ratings report knows it by, or ``None`` for a bot
        the report never rates.
    :param seat: Builds the agent that decides for the bot.
    :param available: Tells whether the bot can play now.
    :param difficulties: The difficulties a match may choose for it; none for a bot
        without levels.
    :param default_difficulty: The difficulty it plays at when a match chooses none.
    :param metered: Whether each of its plays is a paid call.
    :param hidden_when_unavailable: Whether the catalogue lists it only while it is
        available.
    :param commentary: How the bot talks about its plays (BG-66, BG-69): ``comment``
        for Claude's line on each play, ``analysis`` for the network's chances after
        each play, as the TD bots say them (the composition root wraps their seats when
        it has the network), ``none`` for a bot that says nothing.
    """

    id: UserId
    display_name: str
    summary: str
    rating_key: str | None
    seat: SeatFactory
    available: Availability
    difficulties: tuple[Difficulty, ...] = ()
    default_difficulty: Difficulty | None = None
    metered: bool = False
    hidden_when_unavailable: bool = False
    commentary: BotCommentary = "none"


async def _always() -> bool:
    """Say that a bot, which needs nothing but its code, can play."""
    return True


class ChampionCheck:
    """Tells whether the committed champion loads, and logs once when it does not.

    The answer is kept: a champion that fails stays unavailable until the server
    restarts, and the log says so once, not on every request.
    """

    __slots__ = ("_answer",)

    def __init__(self) -> None:
        """Start without an answer; the first call finds it."""
        self._answer: bool | None = None

    async def __call__(self) -> bool:
        """Return whether the champion loads in this process, loading it if need be."""
        if self._answer is None:
            try:
                champion_evaluator()
            except ModelFileError as error:
                _LOGGER.warning(
                    "the TD champion in %s cannot be loaded, so the TD bots are "
                    "unavailable: %s",
                    CHAMPION_FOLDER,
                    error,
                    extra=event("catalogue.unavailable"),
                )
                self._answer = False
            else:
                self._answer = True
        return self._answer


class ModelCheck:
    """Tells whether a committed TD model loads, and logs once when it does not.

    It is :class:`ChampionCheck` for a named model (BG-88): the answer is kept, and the
    log says once why the model's bots are unavailable.

    :param model: The model's name, such as ``td-expert-80``.
    :param models: The folder of the models; the committed one by default.
    """

    __slots__ = ("_answer", "_model", "_models")

    def __init__(self, model: str, models: Path = MODELS_FOLDER) -> None:
        """Keep the model's name and folder; the first call finds the answer."""
        self._model = model
        self._models = models
        self._answer: bool | None = None

    async def __call__(self) -> bool:
        """Return whether the model loads in this process, loading it if need be."""
        if self._answer is None:
            folder = model_folder(self._model, self._models)
            try:
                champion_evaluator(folder)
            except ModelFileError as error:
                _LOGGER.warning(
                    "the TD model %s in %s cannot be loaded, so its bots are "
                    "unavailable: %s",
                    self._model,
                    folder,
                    error,
                    extra=event("catalogue.unavailable"),
                )
                self._answer = False
            else:
                self._answer = True
        return self._answer


def policy_seat(policy_for: Callable[[BotTuning], Policy]) -> SeatFactory:
    """Return a seat factory for a bot that a policy plays, whatever the options.

    The agent thinks in the pool within the tuning's deadline, and the heuristic bot
    decides when the pool cannot (ADR-012).

    :param policy_for: Builds the bot's policy, which must be picklable, from the
        tuning.
    """

    def seat(pool: PolicyPool, tuning: BotTuning, options: SeatOptions) -> Agent:
        """Build the agent of the seat; the ladder bots have no option to read."""
        del options
        return PolicyAgent(
            policy_for(tuning),
            pool=pool,
            fallback=HeuristicPolicy(),
            deadline=tuning.deadline,
        )

    return seat


def _random_policy(_tuning: BotTuning) -> Policy:
    """Return the Random bot's policy: play is no secret, so Python's generator."""
    return RandomPolicy(random.Random())  # noqa: S311


def ladder_entries() -> tuple[CatalogueEntry, ...]:
    """Return the ladder's bots, weakest first, each with a fresh availability check.

    Call it once per server: the TD bots share one check, which keeps its answer.
    """
    champion = ChampionCheck()
    return (
        CatalogueEntry(
            id=RANDOM_BOT_ID,
            display_name="Random",
            summary="Plays a random legal play. Never doubles, always takes.",
            rating_key="random",
            seat=policy_seat(_random_policy),
            available=_always,
        ),
        CatalogueEntry(
            id=UserId("bot-heuristic"),
            display_name="Heuristic",
            summary=(
                "Scores each play with a hand-written evaluation of the position. "
                "Doubles only in a race."
            ),
            rating_key="heuristic",
            seat=policy_seat(lambda _tuning: HeuristicPolicy()),
            available=_always,
        ),
        CatalogueEntry(
            id=UserId("bot-pubeval"),
            display_name="PubEval",
            summary=(
                "Tesauro's benchmark player: scores each play with a linear "
                "evaluation. Doubles only in a race."
            ),
            rating_key="pubeval",
            seat=policy_seat(lambda _tuning: PubEvalPolicy()),
            available=_always,
        ),
        CatalogueEntry(
            id=UserId("bot-heuristic-1ply"),
            display_name="Heuristic 1-ply",
            summary=(
                "Looks one roll ahead: weighs the opponent's best reply to each of "
                "its 21 rolls, by the hand-written evaluation."
            ),
            rating_key="heuristic-1ply",
            seat=policy_seat(
                lambda _tuning: SearchPolicy(HeuristicEvaluator(), plies=1)
            ),
            available=_always,
        ),
        CatalogueEntry(
            id=UserId("bot-td-0ply"),
            display_name="TD 0-ply",
            summary=(
                "A TD-Gammon network trained by self-play picks the play it rates "
                "best, and doubles by the odds it computes."
            ),
            rating_key="td-0ply",
            seat=policy_seat(lambda _tuning: ChampionPolicy(0)),
            available=champion,
            commentary="analysis",
        ),
        CatalogueEntry(
            id=UserId("bot-td-1ply"),
            display_name="TD 1-ply",
            summary="The same network, looking one roll ahead.",
            rating_key="td-1ply",
            seat=policy_seat(lambda _tuning: ChampionPolicy(1)),
            available=champion,
            commentary="analysis",
        ),
        CatalogueEntry(
            id=UserId("bot-td-2ply"),
            display_name="TD 2-ply",
            summary=(
                "The same network, looking two rolls ahead; it may take a few "
                "seconds a move."
            ),
            rating_key="td-2ply",
            seat=policy_seat(
                lambda tuning: ChampionPolicy(2, top_k=4, budget=tuning.budget)
            ),
            available=champion,
            commentary="analysis",
        ),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class VariantBot:
    """One bot of a committed TD variant: its model, its depth and what it says.

    :param model: The model's name, such as ``td-expert-80``.
    :param plies: How many plies the bot looks ahead (0 or 1).
    :param summary: One line about how it plays.
    """

    model: str
    plies: int
    summary: str


VARIANT_BOTS: Final[tuple[VariantBot, ...]] = (
    VariantBot(
        model="td-expert-80",
        plies=0,
        summary=(
            "A TD-Gammon network that reads 33 hand-crafted inputs (shots, escapes, "
            "primes, anchors, the race) beside the usual 196, with 80 hidden units. "
            "It picks the play it rates best, and doubles by the odds it computes."
        ),
    ),
    VariantBot(
        model="td-expert-deep",
        plies=0,
        summary=(
            "The same inputs and two hidden layers of 128 and 64 units. It picks "
            "the play it rates best, and doubles by the odds it computes."
        ),
    ),
    VariantBot(
        model="td-expert-80",
        plies=1,
        summary="The hand-crafted inputs and 80 hidden units, looking one roll ahead.",
    ),
    VariantBot(
        model="td-expert-deep",
        plies=1,
        summary="The hand-crafted inputs, two hidden layers, looking one roll ahead.",
    ),
)
"""The bots of the best two variants, in the order the catalogue lists them after the
ladder (BG-88, Q007): by depth, 0 ply and then 1 ply, and in each the cheaper network
first. The two networks, 80 units and two layers, are level in the gates (the report
says why these two): the first is the cheapest to run, the second has the highest points
per game against PubEval. Their ratings are shown, and do not reorder them, as the
ladder's do not (the 0-ply and the 1-ply bot of a network are not separated by them)."""


def _variant_entry(bot: VariantBot, models: Path) -> CatalogueEntry:
    """Return the entry of one variant's bot."""
    name = bot_name(bot.model, bot.plies)
    return CatalogueEntry(
        id=UserId(f"bot-{name}"),
        display_name=display_name(bot.model, bot.plies),
        summary=bot.summary,
        rating_key=name,
        seat=policy_seat(
            lambda _tuning: ModelPolicy(bot.model, bot.plies, models=models)
        ),
        available=ModelCheck(bot.model, models),
    )


def variant_entries(
    bots: Sequence[VariantBot] = VARIANT_BOTS, models: Path = MODELS_FOLDER
) -> tuple[CatalogueEntry, ...]:
    """Return the entries of the variants' bots, each with its own availability check.

    Each bot's id is ``bot-`` and the arena's name for it, ``td-expert-80-1ply``; its
    display name says what it is, "TD Expert 80, 1-ply". The bots of one model share
    nothing but the folder: each keeps its own answer to "does the model load".

    :param bots: The bots; :data:`VARIANT_BOTS` by default.
    :param models: The folder of the models; the committed one by default.
    :raises ValueError: If a bot's model is the champion, whose bots are the ladder's,
        or its depth is not 0 or 1.
    """
    for bot in bots:
        if bot.model == CHAMPION_NAME:
            msg = f"{bot.model!r} is the champion: its bots are the ladder's"
            raise ValueError(msg)
        if bot.plies not in {0, 1}:
            msg = f"a variant's bot looks 0 or 1 plies ahead, not {bot.plies}"
            raise ValueError(msg)
    return tuple(_variant_entry(bot, models) for bot in bots)


def built_in_entries() -> tuple[CatalogueEntry, ...]:
    """Return the ladder's bots and then the variants' bots: every built-in network bot.

    Call it once per server, as :func:`ladder_entries`: the TD bots share checks that
    keep their answers.
    """
    return (*ladder_entries(), *variant_entries())


def users_of(
    entries: Sequence[CatalogueEntry], created_at: datetime
) -> tuple[User, ...]:
    """Return the users of the entries' bots, which the server seeds when it starts.

    Bots are users, so seats, history and ratings work the same way for them. The
    built-in ones belong to nobody.

    :param entries: The catalogue's entries.
    :param created_at: When they are created: when the server first starts.
    """
    return tuple(
        User(
            id=entry.id,
            kind=UserKind.BOT,
            display_name=entry.display_name,
            roles=frozenset({Role.PLAYER}),
            created_at=created_at,
        )
        for entry in entries
    )


class BuiltInCatalogue:
    """The built-in bots over their entries and the ratings report.

    The order is the entries' order: the ladder as it was measured. Ratings are joined
    to their bots, and shown; they do not reorder the ladder (spec BG-63, Q002): the
    report agrees with the fixed order for every bot it rates but two, Heuristic and
    PubEval, which the ladder's own intervals call level, and a bot the report does not
    know keeps its place.

    :param entries: The bots, weakest first.
    :param ratings: The report's ratings and run; none by default.
    :raises ValueError: If two entries share an id.
    """

    __slots__ = ("_entries", "_ratings")

    def __init__(
        self, entries: Sequence[CatalogueEntry], ratings: Ratings | None = None
    ) -> None:
        """Keep the entries and the ratings."""
        ids = [entry.id for entry in entries]
        if len(set(ids)) != len(ids):
            msg = f"two catalogue entries share an id: {sorted(ids)}"
            raise ValueError(msg)
        self._entries = tuple(entries)
        self._ratings = Ratings() if ratings is None else ratings

    @property
    def entries(self) -> tuple[CatalogueEntry, ...]:
        """The entries, in the order the catalogue lists them."""
        return self._entries

    def agents(
        self,
        pool: PolicyPool,
        tuning: BotTuning,
        options: SeatOptions | None = None,
    ) -> dict[UserId, Agent]:
        """Build the agent of every bot's seat, thinking in ``pool``.

        :param pool: The process pool every bot shares.
        :param tuning: The deadline and the budget.
        :param options: The seat options every agent is built with; none by default.
        """
        chosen = SeatOptions() if options is None else options
        return {entry.id: entry.seat(pool, tuning, chosen) for entry in self._entries}

    async def bots(self) -> tuple[CatalogueBot, ...]:
        """Return the bots, in order, with their availability as it stands now.

        A bot hidden while unavailable is left out while it is; the others keep their
        rungs.
        """
        listed: list[CatalogueBot] = []
        for rung, entry in enumerate(self._entries, start=1):
            bot = await self._bot(entry, rung)
            if bot.available or not entry.hidden_when_unavailable:
                listed.append(bot)
        return tuple(listed)

    async def find(self, bot_id: UserId) -> CatalogueBot | None:
        """Return the bot with this id as it stands now, or ``None``.

        :param bot_id: The bot's user id.
        """
        for rung, entry in enumerate(self._entries, start=1):
            if entry.id == bot_id:
                return await self._bot(entry, rung)
        return None

    async def ratings_run(self) -> RatingsRun | None:
        """Return the run the ratings come from, or ``None`` with no report."""
        return self._ratings.run

    async def _bot(self, entry: CatalogueEntry, rung: int) -> CatalogueBot:
        """Return the entry as the catalogue lists it."""
        key = entry.rating_key
        return CatalogueBot(
            id=entry.id,
            display_name=entry.display_name,
            summary=entry.summary,
            rung=rung,
            available=await entry.available(),
            rating=None if key is None else self._ratings.bots.get(key),
            difficulties=entry.difficulties,
            default_difficulty=entry.default_difficulty,
            metered=entry.metered,
            commentary=entry.commentary,
        )


class CatalogueSeating:
    """The agent of each bot's seat, built per match from the entries' seat factories.

    It implements the application's
    :class:`~backgammon_server.application.catalogue.BotSeating`: the match sessions ask
    it once per seat of a bot, with the match and the seat's difficulty.

    :param entries: The bots that decide inside the server, in a fixed order.
    :param pool: The process pool every bot shares.
    :param tuning: The deadline and the budget.
    :raises ValueError: If two entries share an id.
    """

    __slots__ = ("_entries", "_pool", "_tuning")

    def __init__(
        self, entries: Sequence[CatalogueEntry], *, pool: PolicyPool, tuning: BotTuning
    ) -> None:
        """Keep the entries by id, the pool and the tuning."""
        by_id = {entry.id: entry for entry in entries}
        if len(by_id) != len(entries):
            msg = f"two seating entries share an id: {sorted(by_id)}"
            raise ValueError(msg)
        self._entries = by_id
        self._pool = pool
        self._tuning = tuning

    def bot_ids(self) -> tuple[UserId, ...]:
        """Return the bots whose seats the server plays, in the entries' order."""
        return tuple(self._entries)

    def agent(self, bot_id: UserId, options: SeatOptions) -> Agent | None:
        """Build the agent of a bot's seat, or return ``None`` for another user.

        :param bot_id: The bot.
        :param options: The seat's match and difficulty.
        """
        entry = self._entries.get(bot_id)
        if entry is None:
            return None
        return entry.seat(self._pool, self._tuning, options)
