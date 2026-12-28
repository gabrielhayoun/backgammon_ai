"""The built-in catalogue: the ladder as data, its order, its ratings and its seats.

Spec BG-63, U003. The entries are plain values, so a later ticket adds Claude's by
appending to the tuple (Q011): the last tests do that with entries of their own.
"""

import itertools
import logging
import re
import shutil
from datetime import date
from pathlib import Path
from typing import Final

import pytest
from server_builders import NOW, run_async

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import Decision, DecisionRequest
from backgammon_ai.policies import HeuristicPolicy, PubEvalPolicy, RandomPolicy
from backgammon_ai.policy import Policy
from backgammon_ai.policy_agent import PolicyAgent
from backgammon_ai.pool import PolicyPool
from backgammon_ai.search import SearchPolicy
from backgammon_ai.td import (
    CHAMPION_FOLDER,
    ChampionPolicy,
    ModelFileError,
    ModelPolicy,
)
from backgammon_protocol import IDENTIFIER_PATTERN, MAX_IDENTIFIER_LENGTH
from backgammon_server.application import (
    BotRating,
    MatchId,
    PubEvalRecord,
    RatingsRun,
    Role,
    SeatOptions,
    UserId,
    UserKind,
)
from backgammon_server.infrastructure import catalogue as catalogue_module
from backgammon_server.infrastructure.catalogue import (
    BOT_DEADLINE,
    RANDOM_BOT_ID,
    VARIANT_BOTS,
    BotTuning,
    BuiltInCatalogue,
    CatalogueEntry,
    CatalogueSeating,
    ChampionCheck,
    ModelCheck,
    VariantBot,
    built_in_entries,
    ladder_entries,
    policy_seat,
    users_of,
    variant_entries,
)
from backgammon_server.infrastructure.ratings import Ratings, read_ratings

LADDER: Final = (
    ("bot-random", "random", "Random"),
    ("bot-heuristic", "heuristic", "Heuristic"),
    ("bot-pubeval", "pubeval", "PubEval"),
    ("bot-heuristic-1ply", "heuristic-1ply", "Heuristic 1-ply"),
    ("bot-td-0ply", "td-0ply", "TD 0-ply"),
    ("bot-td-1ply", "td-1ply", "TD 1-ply"),
    ("bot-td-2ply", "td-2ply", "TD 2-ply"),
)
"""Each bot's id, the arena's name for it, and its display name, weakest first."""

LEVEL_PAIR: Final = {"heuristic", "pubeval"}
"""The two bots the ladder calls level, whose ratings the report may put either way."""


def rating(fibs: float) -> BotRating:
    """A rating whose FIBS number is ``fibs``."""
    return BotRating(
        fibs_rating=fibs,
        matches_played=500,
        matches_won=250,
        vs_pubeval=PubEvalRecord(games=1000, points_per_game=0.5, low=0.4, high=0.6),
    )


RUN: Final = RatingsRun(
    as_of=date(2026, 12, 25),
    match_length=5,
    matches=1500,
    matches_per_pair=100,
    cube=True,
)
"""The run behind the ratings of the tests."""


# ------------------------------------------------------------------ the ladder


def test_the_ladder_is_seven_bots_weakest_first() -> None:
    entries = ladder_entries()

    assert [(e.id, e.rating_key, e.display_name) for e in entries] == list(LADDER)
    assert all(e.summary for e in entries)
    assert RANDOM_BOT_ID == "bot-random"


def test_every_ladder_id_is_a_bot_id_the_wire_accepts() -> None:

    for entry in ladder_entries():
        assert re.fullmatch(IDENTIFIER_PATTERN, entry.id)
        assert len(entry.id) <= MAX_IDENTIFIER_LENGTH


def test_the_users_of_the_ladder_are_bots_that_belong_to_nobody() -> None:
    users = users_of(ladder_entries(), NOW)

    assert [user.id for user in users] == [bot_id for bot_id, _, _ in LADDER]
    assert {
        (user.kind, user.roles, user.owner_id, user.created_at) for user in users
    } == {(UserKind.BOT, frozenset({Role.PLAYER}), None, NOW)}
    assert [user.display_name for user in users] == [name for _, _, name in LADDER]


# ------------------------------------------------------------------ the order


@run_async
async def test_without_ratings_the_order_is_the_fixed_one() -> None:
    catalogue = BuiltInCatalogue(ladder_entries())

    bots = await catalogue.bots()

    assert [bot.id for bot in bots] == [bot_id for bot_id, _, _ in LADDER]
    assert [bot.rung for bot in bots] == [1, 2, 3, 4, 5, 6, 7]
    assert {bot.rating for bot in bots} == {None}


@run_async
async def test_ratings_are_joined_to_their_bots_by_key_and_do_not_reorder_them() -> (
    None
):
    ratings = Ratings(
        bots={"random": rating(560), "td-1ply": rating(2068), "td-0ply": rating(2100)},
        run=RUN,
    )
    catalogue = BuiltInCatalogue(ladder_entries(), ratings)

    bots = await catalogue.bots()

    assert [bot.id for bot in bots] == [bot_id for bot_id, _, _ in LADDER]
    assert [bot.rung for bot in bots] == [1, 2, 3, 4, 5, 6, 7]
    assert {bot.id: bot.rating for bot in bots if bot.rating} == {
        "bot-random": rating(560),
        "bot-td-1ply": rating(2068),
        "bot-td-0ply": rating(2100),
    }
    assert await catalogue.ratings_run() == RUN


@run_async
async def test_a_report_that_reverses_two_neighbours_keeps_the_order() -> None:
    ratings = Ratings(bots={"heuristic": rating(1400), "pubeval": rating(1500)})

    bots = await BuiltInCatalogue(ladder_entries(), ratings).bots()

    assert [bot.id for bot in bots[1:3]] == ["bot-heuristic", "bot-pubeval"]


@run_async
async def test_without_a_report_there_are_no_ratings_and_no_run() -> None:
    catalogue = BuiltInCatalogue(ladder_entries())

    assert await catalogue.ratings_run() is None
    assert {bot.rating for bot in await catalogue.bots()} == {None}


@run_async
async def test_the_committed_report_agrees_with_the_ladder_but_for_the_level_pair() -> (
    None
):
    """The fixed order is the measured ladder: a new report that disagrees with it
    fails here, and someone decides which is right (spec BG-63, Q002)."""
    ratings = read_ratings()
    assert ratings.run is not None, "the committed report is read"
    bots = await BuiltInCatalogue(ladder_entries(), ratings).bots()
    rated = [
        (entry.rating_key, bot)
        for entry, bot in zip(ladder_entries(), bots, strict=True)
        if bot.rating
    ]

    for (before_key, before), (after_key, after) in itertools.pairwise(rated):
        assert before.rating is not None
        assert after.rating is not None
        level = {before_key, after_key} == LEVEL_PAIR
        assert level or before.rating.fibs_rating <= after.rating.fibs_rating, (
            before_key,
            after_key,
        )


@run_async
async def test_a_rating_for_a_bot_that_is_not_in_the_catalogue_is_ignored() -> None:
    bots = await BuiltInCatalogue(
        ladder_entries(), Ratings(bots={"heuristic-2ply": rating(1900)})
    ).bots()

    assert [bot.id for bot in bots] == [bot_id for bot_id, _, _ in LADDER]
    assert {bot.rating for bot in bots} == {None}


# ------------------------------------------------------------------ availability


@run_async
async def test_find_returns_a_bot_with_its_rung_and_none_for_an_unknown_id() -> None:
    catalogue = BuiltInCatalogue(
        ladder_entries(), Ratings(bots={"td-1ply": rating(1700)})
    )

    found = await catalogue.find(UserId("bot-td-1ply"))

    assert found is not None
    assert (found.display_name, found.rung, found.rating) == (
        "TD 1-ply",
        6,
        rating(1700),
    )
    assert await catalogue.find(UserId("bot-nobody")) is None


def test_two_entries_may_not_share_an_id() -> None:
    entry = ladder_entries()[0]

    with pytest.raises(ValueError, match="share an id"):
        BuiltInCatalogue([entry, entry])


@run_async
async def test_the_champion_is_there_so_every_ladder_bot_is_available() -> None:
    bots = await BuiltInCatalogue(ladder_entries()).bots()

    assert all(bot.available for bot in bots)


@run_async
async def test_a_champion_that_cannot_load_makes_the_td_bots_unavailable_and_is_logged(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(*_args: object) -> None:
        raise ModelFileError("manifest.json is missing")

    monkeypatch.setattr(catalogue_module, "champion_evaluator", broken)
    catalogue = BuiltInCatalogue(ladder_entries())

    with caplog.at_level(logging.WARNING, logger=catalogue_module.__name__):
        first = await catalogue.bots()
        second = await catalogue.bots()

    assert [(bot.id, bot.available) for bot in first] == [
        ("bot-random", True),
        ("bot-heuristic", True),
        ("bot-pubeval", True),
        ("bot-heuristic-1ply", True),
        ("bot-td-0ply", False),
        ("bot-td-1ply", False),
        ("bot-td-2ply", False),
    ]
    assert second == first
    assert len(caplog.records) == 1, "the cause is logged once"
    assert "manifest.json is missing" in caplog.text


@run_async
async def test_the_champion_check_keeps_its_answer() -> None:
    check = ChampionCheck()

    assert await check() is True
    assert await check() is True


# ------------------------------------------------------------------ the seats


def test_every_ladder_bot_is_an_agent_in_the_pool_with_the_heuristic_fallback() -> None:
    with PolicyPool(workers=1) as pool:
        agents = BuiltInCatalogue(ladder_entries()).agents(pool, BotTuning())

    assert list(agents) == [bot_id for bot_id, _, _ in LADDER]
    for agent in agents.values():
        assert isinstance(agent, PolicyAgent)
        assert agent.pool is pool
        assert isinstance(agent.fallback, HeuristicPolicy)
        assert agent.deadline == BOT_DEADLINE == 5.0


def test_each_rung_plays_its_own_policy_at_the_measured_depth() -> None:
    with PolicyPool(workers=1) as pool:
        agents = BuiltInCatalogue(ladder_entries()).agents(
            pool, BotTuning(deadline=5.0, budget=4.0)
        )

    policies: dict[str, Policy] = {
        str(bot_id): agent.policy for bot_id, agent in policies_of(agents).items()
    }
    assert isinstance(policies["bot-random"], RandomPolicy)
    assert isinstance(policies["bot-heuristic"], HeuristicPolicy)
    assert isinstance(policies["bot-pubeval"], PubEvalPolicy)
    one_ply = policies["bot-heuristic-1ply"]
    assert isinstance(one_ply, SearchPolicy)
    assert (one_ply.plies, one_ply.budget) == (1, None)
    td = {
        bot_id: policies[bot_id]
        for bot_id in ("bot-td-0ply", "bot-td-1ply", "bot-td-2ply")
    }
    assert all(isinstance(policy, ChampionPolicy) for policy in td.values())
    assert [
        (p.plies, p.top_k, p.budget)
        for p in td.values()
        if isinstance(p, ChampionPolicy)
    ] == [
        (0, 8, None),
        (1, 8, None),
        (2, 4, 4.0),
    ]


def policies_of(agents: dict[UserId, Agent]) -> dict[UserId, PolicyAgent]:
    """The agents of the ladder, which are all policy agents."""
    found = {}
    for bot_id, agent in agents.items():
        assert isinstance(agent, PolicyAgent)
        found[bot_id] = agent
    return found


def test_the_deadline_and_the_budget_of_the_tuning_reach_the_seats() -> None:
    with PolicyPool(workers=1) as pool:
        agents = BuiltInCatalogue(ladder_entries()).agents(
            pool, BotTuning(deadline=2.5, budget=1.5)
        )

    seats = policies_of(agents)
    assert {agent.deadline for agent in seats.values()} == {2.5}
    two_ply = seats[UserId("bot-td-2ply")].policy
    assert isinstance(two_ply, ChampionPolicy)
    assert two_ply.budget == 1.5


# --------------------------------------------------------------- the variants (BG-88)

EXPERT_80: Final = (
    VariantBot(model="td-expert-80", plies=0, summary="The expert inputs, greedy."),
    VariantBot(
        model="td-expert-80", plies=1, summary="The expert inputs, a roll ahead."
    ),
)
"""Two bots of one model, for the tests that need some."""


@pytest.fixture
def models(tmp_path: Path) -> Path:
    """A folder of models holding ``td-expert-80``: a copy of the champion's files."""
    shutil.copytree(CHAMPION_FOLDER, tmp_path / "td-expert-80")
    return tmp_path


def test_a_variants_bot_is_keyed_and_named_by_its_model_and_depth(
    models: Path,
) -> None:
    entries = variant_entries(EXPERT_80, models)

    assert [(e.id, e.rating_key, e.display_name) for e in entries] == [
        ("bot-td-expert-80-0ply", "td-expert-80-0ply", "TD Expert 80, 0-ply"),
        ("bot-td-expert-80-1ply", "td-expert-80-1ply", "TD Expert 80, 1-ply"),
    ]
    assert [e.summary for e in entries] == [bot.summary for bot in EXPERT_80]
    assert {e.commentary for e in entries} == {"none"}
    assert {(e.metered, e.difficulties) for e in entries} == {(False, ())}


def test_the_ladder_is_not_the_variants_and_the_built_ins_are_both() -> None:
    ladder = ladder_entries()
    built_in = built_in_entries()

    assert [e.id for e in built_in[: len(ladder)]] == [e.id for e in ladder]
    assert [e.id for e in built_in[len(ladder) :]] == [e.id for e in variant_entries()]
    assert [e.id for e in ladder] == [bot_id for bot_id, _, _ in LADDER]


def test_every_variants_id_is_a_bot_id_the_wire_accepts_and_is_new() -> None:
    ids = [entry.id for entry in built_in_entries()]

    assert len(set(ids)) == len(ids)
    for entry in variant_entries():
        assert re.fullmatch(IDENTIFIER_PATTERN, entry.id)
        assert len(entry.id) <= MAX_IDENTIFIER_LENGTH
        assert entry.id.startswith("bot-td-")


@pytest.mark.parametrize(
    ("model", "plies", "why"),
    [
        ("td-raw-80", 1, "the champion"),
        ("td-expert-80", 2, "0 or 1"),
    ],
)
def test_a_variants_bot_is_not_the_champion_and_not_deeper_than_one_ply(
    model: str, plies: int, why: str
) -> None:
    with pytest.raises(ValueError, match=why):
        variant_entries((VariantBot(model=model, plies=plies, summary="x"),))


def test_a_variants_seat_plays_its_own_model_at_its_depth(models: Path) -> None:
    zero, one = variant_entries(EXPERT_80, models)

    with PolicyPool(workers=1) as pool:
        seats = [entry.seat(pool, BotTuning(), SeatOptions()) for entry in (zero, one)]

    policies = [seat.policy for seat in seats if isinstance(seat, PolicyAgent)]
    assert len(policies) == 2
    assert all(isinstance(policy, ModelPolicy) for policy in policies)
    assert [
        (p.model, p.plies, p.models) for p in policies if isinstance(p, ModelPolicy)
    ] == [("td-expert-80", 0, models), ("td-expert-80", 1, models)]
    for seat in seats:
        assert isinstance(seat, PolicyAgent)
        assert isinstance(seat.fallback, HeuristicPolicy)
        assert seat.deadline == BOT_DEADLINE


@run_async
async def test_a_variants_bots_are_available_while_the_model_loads(
    models: Path,
) -> None:
    bots = await BuiltInCatalogue(variant_entries(EXPERT_80, models)).bots()

    assert [bot.available for bot in bots] == [True, True]


@run_async
async def test_a_model_that_cannot_load_makes_its_bots_unavailable_and_is_logged_once(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    catalogue = BuiltInCatalogue(variant_entries(EXPERT_80, tmp_path))

    with caplog.at_level(logging.WARNING, logger=catalogue_module.__name__):
        first = await catalogue.bots()
        second = await catalogue.bots()

    assert [bot.available for bot in first] == [False, False]
    assert second == first
    assert len(caplog.records) == 2, "one for each bot's own check, not one a request"
    assert "td-expert-80" in caplog.text


@run_async
async def test_the_model_check_keeps_its_answer(models: Path) -> None:
    check = ModelCheck("td-expert-80", models)

    assert await check() is True
    assert await check() is True


@run_async
async def test_the_variants_bots_are_listed_after_the_ladder_and_rated_by_key(
    models: Path,
) -> None:
    ratings = Ratings(
        bots={"td-expert-80-1ply": rating(2150), "td-1ply": rating(2068)}, run=RUN
    )
    catalogue = BuiltInCatalogue(
        (*ladder_entries(), *variant_entries(EXPERT_80, models)), ratings
    )

    bots = await catalogue.bots()

    assert [bot.id for bot in bots][:7] == [bot_id for bot_id, _, _ in LADDER]
    assert [(bot.id, bot.rung) for bot in bots[7:]] == [
        ("bot-td-expert-80-0ply", 8),
        ("bot-td-expert-80-1ply", 9),
    ]
    assert [bot.rating for bot in bots[7:]] == [None, rating(2150)]
    assert bots[5].rating == rating(2068), "the ladder's rating is its own"


@run_async
async def test_the_committed_variants_are_available_and_rated_with_pubeval() -> None:
    ratings = read_ratings()
    bots = await BuiltInCatalogue(variant_entries(), ratings).bots()

    assert [bot.id for bot in bots] == [
        f"bot-{b.model}-{b.plies}ply" for b in VARIANT_BOTS
    ]
    assert all(bot.available for bot in bots)
    for bot in bots:
        assert bot.rating is not None, bot.id
        assert bot.rating.vs_pubeval is not None, bot.id
        assert bot.rating.vs_pubeval.low > 0, bot.id


@run_async
async def test_the_committed_variants_are_listed_by_depth_and_keep_their_order() -> (
    None
):
    """The catalogue lists the variants' bots 0 ply first, then 1 ply, and the ratings
    do not reorder them: the two bots of one network are not separated by a rating
    (spec BG-88, Q007)."""
    bots = await BuiltInCatalogue(variant_entries(), read_ratings()).bots()

    assert [bot.id for bot in bots] == [
        "bot-td-expert-80-0ply",
        "bot-td-expert-deep-0ply",
        "bot-td-expert-80-1ply",
        "bot-td-expert-deep-1ply",
    ]
    assert [bot.rung for bot in bots] == [1, 2, 3, 4]
    depths = [bot.id.removesuffix("ply")[-1] for bot in bots]
    assert depths == sorted(depths)


# ------------------------------------------------------------------ more entries


class Marked(Agent):
    """An agent that says which options it was built with."""

    def __init__(self, options: SeatOptions) -> None:
        self.options = options

    async def decide(self, request: DecisionRequest) -> Decision:
        raise NotImplementedError  # not asked in these tests


def a_claude_like_entry(bot_id: str, rung_key: str | None = None) -> CatalogueEntry:
    """A parameterised entry of the kind BG-65 adds: its own seat and availability."""

    async def switched_off() -> bool:
        return False

    def seat(_pool: PolicyPool, _tuning: BotTuning, options: SeatOptions) -> Agent:
        return Marked(options)

    return CatalogueEntry(
        id=UserId(bot_id),
        display_name=f"Model {bot_id}",
        summary="An entry that a later ticket adds.",
        rating_key=rung_key,
        seat=seat,
        available=switched_off,
    )


@run_async
async def test_an_added_entry_is_listed_seated_and_seeded_like_the_others() -> None:
    entries = (*ladder_entries(), a_claude_like_entry("bot-claude-a"))
    catalogue = BuiltInCatalogue(entries)

    bots = await catalogue.bots()

    assert bots[-1].id == "bot-claude-a"
    assert (bots[-1].rung, bots[-1].available, bots[-1].rating) == (8, False, None)
    assert users_of(entries, NOW)[-1].id == "bot-claude-a"
    with PolicyPool(workers=1) as pool:
        agents = catalogue.agents(pool, BotTuning(), SeatOptions(difficulty="hard"))
    seat = agents[UserId("bot-claude-a")]
    assert isinstance(seat, Marked)
    assert seat.options == SeatOptions(difficulty="hard")


def test_the_ladder_seats_ignore_the_options_of_a_match() -> None:
    entry = ladder_entries()[1]

    with PolicyPool(workers=1) as pool:
        plain = entry.seat(pool, BotTuning(), SeatOptions())
        hard = entry.seat(pool, BotTuning(), SeatOptions(difficulty="hard"))

    assert isinstance(plain, PolicyAgent)
    assert isinstance(hard, PolicyAgent)
    assert type(plain.policy) is type(hard.policy)


def test_a_policy_seat_builds_its_policy_from_the_tuning() -> None:
    seats = policy_seat(lambda tuning: ChampionPolicy(1, budget=tuning.budget))

    with PolicyPool(workers=1) as pool:
        agent = seats(pool, BotTuning(deadline=3.0, budget=2.0), SeatOptions())

    assert isinstance(agent, PolicyAgent)
    assert isinstance(agent.policy, ChampionPolicy)
    assert (agent.deadline, agent.policy.budget) == (3.0, 2.0)


# --------------------------------------------------------------------- BG-65


def a_metered_entry(bot_id: str, *, available: bool) -> CatalogueEntry:
    """An entry like Claude's: levels, metered, listed only while it can play."""

    async def can_play() -> bool:
        return available

    def seat(_pool: PolicyPool, _tuning: BotTuning, options: SeatOptions) -> Agent:
        return Marked(options)

    return CatalogueEntry(
        id=UserId(bot_id),
        display_name=f"Model {bot_id}",
        summary="A bot whose plays are paid calls.",
        rating_key=None,
        seat=seat,
        available=can_play,
        difficulties=("easy", "medium", "hard"),
        default_difficulty="medium",
        metered=True,
        hidden_when_unavailable=True,
        commentary="comment",
    )


@run_async
async def test_a_hidden_bot_is_listed_only_while_it_can_play_and_still_found() -> None:
    entries = (
        *ladder_entries(),
        a_metered_entry("bot-claude-a", available=False),
        a_metered_entry("bot-claude-b", available=True),
    )
    catalogue = BuiltInCatalogue(entries)

    bots = await catalogue.bots()
    hidden = await catalogue.find(UserId("bot-claude-a"))

    assert [bot.id for bot in bots][-1] == "bot-claude-b"
    assert "bot-claude-a" not in [bot.id for bot in bots]
    assert bots[-1].rung == 9
    assert (bots[-1].difficulties, bots[-1].default_difficulty, bots[-1].metered) == (
        ("easy", "medium", "hard"),
        "medium",
        True,
    )
    assert hidden is not None
    assert (hidden.available, hidden.rung) == (False, 8)


@run_async
async def test_the_ladder_bots_have_no_levels_and_are_not_metered() -> None:
    bots = await BuiltInCatalogue(ladder_entries()).bots()

    assert {
        (bot.difficulties, bot.default_difficulty, bot.metered) for bot in bots
    } == {((), None, False)}


@run_async
async def test_the_catalogue_says_how_each_bot_talks_about_its_plays() -> None:
    entries = (*ladder_entries(), a_metered_entry("bot-claude-a", available=True))

    bots = await BuiltInCatalogue(entries).bots()

    assert {bot.id: bot.commentary for bot in bots} == {
        "bot-random": "none",
        "bot-heuristic": "none",
        "bot-pubeval": "none",
        "bot-heuristic-1ply": "none",
        "bot-td-0ply": "analysis",
        "bot-td-1ply": "analysis",
        "bot-td-2ply": "analysis",
        "bot-claude-a": "comment",
    }
    found = await BuiltInCatalogue(entries).find(UserId("bot-td-1ply"))
    assert found is not None
    assert found.commentary == "analysis"


def test_the_seating_builds_a_seat_per_match_with_its_options() -> None:
    entries = (*ladder_entries(), a_metered_entry("bot-claude-a", available=True))

    with PolicyPool(workers=1) as pool:
        seating = CatalogueSeating(entries, pool=pool, tuning=BotTuning())
        options = SeatOptions(difficulty="easy", match_id=MatchId("m-1"))
        seat = seating.agent(UserId("bot-claude-a"), options)
        ladder = seating.agent(RANDOM_BOT_ID, options)
        nobody = seating.agent(UserId("alice"), options)

    assert seating.bot_ids() == tuple(entry.id for entry in entries)
    assert isinstance(seat, Marked)
    assert seat.options == options
    assert isinstance(ladder, PolicyAgent)
    assert nobody is None


def test_a_seating_refuses_two_entries_with_one_id() -> None:
    entry = a_metered_entry("bot-claude-a", available=True)

    with PolicyPool(workers=1) as pool, pytest.raises(ValueError, match="share an id"):
        CatalogueSeating((entry, entry), pool=pool, tuning=BotTuning())
