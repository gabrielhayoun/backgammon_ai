"""The round-robin: its schedule, its workers, its standings and its report."""

import random
import signal

import pytest
from ai_test_arena import InlineAgent, InterruptingPolicy

from backgammon_ai.arena.errors import UnknownBotError
from backgammon_ai.arena.games import GameRecord
from backgammon_ai.arena.match_report import MatchLog, Pairing, PlayedMatch
from backgammon_ai.arena.matches import (
    MatchRecord,
    MatchSeries,
    play_matches,
    unit_bot_source,
)
from backgammon_ai.arena.registry import REGISTRY, AgentBot, PolicyBot, Registry
from backgammon_ai.arena.roundrobin import (
    RoundRobin,
    Standing,
    choose_workers,
    format_round_robin,
    pair_seed,
    play_fixture,
    play_round_robin,
    schedule,
    standings,
)
from backgammon_ai.arena.roundrobin import (
    _ignore_interrupts as ignore_interrupts,
)
from backgammon_ai.arena.roundrobin import (
    _play_in_worker as play_in_worker,
)
from backgammon_ai.arena.seats import PolicySeat
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.policies import RandomPolicy
from backgammon_engine import MatchSettings, Side, WinLevel

ONE_POINT = MatchSettings(length=1, crawford=True, jacoby=False, max_cube=1)
"""A 1-point match without the cube: one game decides it."""

THREE = MatchSettings(length=3, crawford=True, jacoby=False, max_cube=4)
"""A 3-point match with the cube up to 4."""

TRIO = Registry(
    PolicyBot(name=name, summary="At random.", build=RandomPolicy)
    for name in ("amy", "bob", "cat")
)
"""Three random bots under their own names, and no worker to know them."""


def plan(
    names: tuple[str, ...] = ("amy", "bob", "cat"),
    *,
    matches: int = 4,
    seed: int = 1,
    duplicate: bool = True,
    settings: MatchSettings = ONE_POINT,
) -> RoundRobin:
    """Return a round-robin plan, small by default."""
    return RoundRobin(
        names=names, matches=matches, seed=seed, settings=settings, duplicate=duplicate
    )


def test_a_plan_has_every_pair_of_the_listed_bots_in_order() -> None:
    assert plan(("a", "b", "c")).pairs == (("a", "b"), ("a", "c"), ("b", "c"))


def test_a_plan_has_as_many_units_as_each_pair_plays() -> None:
    assert plan(matches=6, duplicate=True).units == 3
    assert plan(matches=6, duplicate=False).units == 6


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"names": ("amy",)}, "at least two bots"),
        ({"names": ("amy", "bob", "amy")}, "more than once"),
        ({"matches": 0}, "at least one match"),
        ({"matches": 3}, "must be even"),
    ],
)
def test_a_plan_refuses_what_cannot_be_played(
    kwargs: dict[str, object], message: str
) -> None:
    with pytest.raises(InvalidConfigurationError, match=message):
        plan(**kwargs)  # type: ignore[arg-type]


def test_a_pair_seed_depends_on_the_seed_and_the_names_alone() -> None:
    assert pair_seed(1, "amy", "bob") == pair_seed(1, "amy", "bob")
    assert 0 <= pair_seed(1, "amy", "bob") < 2**31
    seeds = {
        pair_seed(1, "amy", "bob"),
        pair_seed(2, "amy", "bob"),
        pair_seed(1, "amy", "cat"),
        pair_seed(1, "bob", "amy"),
    }
    assert len(seeds) == 4


def test_the_schedule_plays_every_pair_once_in_each_round() -> None:
    fixtures = schedule(plan(matches=6, duplicate=True))

    assert len(fixtures) == 9
    for round_ in range(3):
        pairs = [(f.first, f.second) for f in fixtures[3 * round_ : 3 * round_ + 3]]
        assert sorted(pairs) == [("amy", "bob"), ("amy", "cat"), ("bob", "cat")]
        assert {f.unit for f in fixtures[3 * round_ : 3 * round_ + 3]} == {round_}


def test_the_schedule_depends_on_the_seed_alone() -> None:
    assert schedule(plan(seed=5)) == schedule(plan(seed=5))
    orders = {
        tuple((f.first, f.second) for f in schedule(plan(seed=seed)))
        for seed in range(12)
    }
    assert len(orders) > 1


def test_a_fixture_carries_its_pairs_series() -> None:
    (fixture, *_) = schedule(plan(seed=3, matches=4, duplicate=True))

    assert fixture.series == MatchSeries(
        matches=4,
        seed=pair_seed(3, fixture.first, fixture.second),
        duplicate=True,
        settings=ONE_POINT,
    )


def test_adding_a_bot_changes_no_other_pair() -> None:
    small = {(f.first, f.second): f.series for f in schedule(plan(("amy", "bob")))}
    large = {(f.first, f.second): f.series for f in schedule(plan())}

    assert large[("amy", "bob")] == small[("amy", "bob")]


def test_every_match_is_scheduled_once_with_its_order() -> None:
    result = play_round_robin(plan(), registry=TRIO)

    assert [played.order for played in result.log.played] == list(range(12))
    pairs = {(p.first, p.second) for p in result.log.played}
    assert pairs == {("amy", "bob"), ("amy", "cat"), ("bob", "cat")}
    for pair in pairs:
        indices = [
            p.record.index for p in result.log.played if (p.first, p.second) == pair
        ]
        assert sorted(indices) == [0, 1, 2, 3]
    assert not result.interrupted


def test_a_pair_plays_the_matches_the_series_command_plays_with_its_seed() -> None:
    result = play_round_robin(plan(seed=4, settings=THREE), registry=TRIO)
    fixture = schedule(result.plan)[0]

    def make(unit: int) -> tuple[PolicySeat, PolicySeat]:
        """Seat the pair's two bots as the command line does."""
        first, second = (
            PolicySeat(
                RandomPolicy(unit_bot_source(fixture.series.seed, unit, position))
            )
            for position in (1, 2)
        )
        return first, second

    replayed = list(play_matches(make, fixture.series))

    mine = [
        p.record
        for p in result.log.played
        if (p.first, p.second) == (fixture.first, fixture.second)
    ]
    assert sorted(mine, key=lambda record: record.index) == replayed


def test_the_same_seed_gives_the_same_matches_and_another_gives_others() -> None:
    once = play_round_robin(plan(seed=7), registry=TRIO).log
    again = play_round_robin(plan(seed=7), registry=TRIO).log
    other = play_round_robin(plan(seed=8), registry=TRIO).log

    assert once == again
    assert once != other


def test_a_fixture_is_played_from_its_own_sources() -> None:
    fixtures = schedule(plan(seed=9, settings=THREE))

    alone = play_fixture(fixtures[4], TRIO)
    result = play_round_robin(plan(seed=9, settings=THREE), registry=TRIO)

    assert [p.record for p in result.log.played if p.order in (8, 9)] == list(alone)


def test_workers_play_the_same_matches_as_one_process() -> None:
    names = ("random", "heuristic", "pubeval")
    run = plan(names, matches=4, seed=2, settings=ONE_POINT)

    alone = play_round_robin(run, workers=1)
    shared = play_round_robin(run, workers=2)

    assert alone.log == shared.log
    assert len(alone.log.played) == 12


def test_the_worker_function_plays_a_fixture_with_the_built_in_bots() -> None:
    run = plan(("random", "heuristic"), matches=2, seed=3)
    (fixture, *_) = schedule(run)

    assert play_in_worker(fixture) == play_fixture(fixture, REGISTRY)


def test_a_worker_ignores_ctrl_c_so_that_the_parent_stops_the_run() -> None:
    before = signal.getsignal(signal.SIGINT)
    try:
        ignore_interrupts()
        assert signal.getsignal(signal.SIGINT) is signal.SIG_IGN
    finally:
        signal.signal(signal.SIGINT, before)


def test_more_than_one_worker_needs_the_built_in_bots() -> None:
    with pytest.raises(InvalidConfigurationError, match="built-in"):
        play_round_robin(plan(), registry=TRIO, workers=2)


def test_an_unknown_bot_is_refused_before_anything_is_played() -> None:
    with pytest.raises(UnknownBotError, match="gnubg"):
        play_round_robin(plan(("amy", "gnubg")), registry=TRIO)


def test_a_bot_that_asks_a_remote_model_plays_on_threads_with_any_registry() -> None:
    claude = AgentBot(
        name="claude",
        summary="Remote.",
        build=lambda source: InlineAgent(RandomPolicy(source)),
    )

    result = play_round_robin(
        plan(("amy", "claude")), registry=TRIO.with_bot(claude), workers=2
    )

    assert result.workers == 2
    assert len(result.log.played) == plan(("amy", "claude")).matches
    assert result.spend_stop is None
    assert result.calls == 0


def test_workers_are_chosen_within_what_the_run_can_use() -> None:
    assert choose_workers(3, 100) == 3
    assert choose_workers(8, 2) == 2
    assert choose_workers(None, 1) == 1
    assert choose_workers(None, 100) >= 1


def test_a_worker_count_below_one_is_refused() -> None:
    with pytest.raises(InvalidConfigurationError, match="at least one worker"):
        choose_workers(0, 10)


def test_an_interrupted_run_reports_the_matches_finished_in_schedule_order() -> None:
    built: list[int] = []

    def build(source: random.Random) -> InterruptingPolicy | RandomPolicy:
        """Build a bot that is fine twice, and then stops the run at its first plays."""
        built.append(1)
        policy = RandomPolicy(source)
        return policy if len(built) <= 2 else InterruptingPolicy(policy, plays=3)

    interrupting = Registry(
        [
            PolicyBot(name="amy", summary="Stops the run.", build=build),
            PolicyBot(name="bob", summary="At random.", build=RandomPolicy),
        ]
    )
    run = plan(("amy", "bob"), matches=6, duplicate=False)
    whole = play_round_robin(run, registry=TRIO).log.played

    result = play_round_robin(run, registry=interrupting)

    assert result.interrupted
    assert result.log.played == whole[:2]


def record(index: int, first_wins: bool) -> MatchRecord:
    """Build the record of a 1-point match that the first seat won, or lost."""
    first = Side.WHITE if index % 2 == 0 else Side.BLACK
    return MatchRecord(
        index=index,
        first=first,
        winner=first if first_wins else first.opponent,
        first_score=1 if first_wins else 0,
        second_score=0 if first_wins else 1,
        games=(),
    )


def hand_log(results: dict[tuple[str, str], list[bool]]) -> MatchLog:
    """Build a log of 1-point matches from who won each pair's matches, in order."""
    played: list[PlayedMatch] = []
    pairings: list[Pairing] = []
    for number, ((first, second), wins) in enumerate(results.items()):
        pairings.append(Pairing(first=first, second=second, seed=number))
        played += [
            PlayedMatch(
                order=len(played) + index,
                first=first,
                second=second,
                record=record(index, won),
            )
            for index, won in enumerate(wins)
        ]
    return MatchLog(
        seed=1,
        settings=ONE_POINT,
        duplicate=False,
        matches=max(len(wins) for wins in results.values()),
        pairings=tuple(pairings),
        played=tuple(played),
    )


def test_the_ranking_orders_bots_by_their_share_of_the_matches_they_won() -> None:
    log = hand_log(
        {
            ("amy", "bob"): [True, True, False, True],
            ("amy", "cat"): [False, False, False, True],
            ("bob", "cat"): [True, True, True, True],
        }
    )

    ranked = standings(log)

    assert [s.name for s in ranked] == ["bob", "amy", "cat"]
    assert [(s.wins, s.matches) for s in ranked] == [(5, 8), (4, 8), (3, 8)]


def test_equal_shares_keep_the_order_the_bots_were_listed_in() -> None:
    log = hand_log({("amy", "bob"): [True, False]})

    assert [s.name for s in standings(log)] == ["amy", "bob"]


def test_a_bot_without_a_match_is_left_out_of_the_ranking() -> None:
    log = hand_log({("amy", "bob"): [True, False]})
    log = MatchLog(
        seed=log.seed,
        settings=log.settings,
        duplicate=log.duplicate,
        matches=log.matches,
        pairings=(*log.pairings, Pairing(first="amy", second="cat", seed=5)),
        played=log.played,
    )

    assert [s.name for s in standings(log)] == ["amy", "bob"]


def test_a_standing_has_a_wilson_interval_and_points_per_match() -> None:
    log = hand_log({("amy", "bob"): [True, True, True, False]})

    amy, bob = standings(log)

    assert (amy.matches, amy.wins, amy.win_rate) == (4, 3, 0.75)
    assert amy.points_per_match == 0.5
    assert bob.points_per_match == -0.5
    assert amy.points_interval is not None
    assert amy.win_interval.low < 0.75 < amy.win_interval.high
    assert isinstance(amy, Standing)


def test_the_report_tells_the_pairs_and_the_ranking() -> None:
    log = hand_log(
        {
            ("amy", "bob"): [True, True, False, True],
            ("amy", "cat"): [False, False, False, True],
        }
    )
    run = plan(("amy", "bob", "cat"), matches=4, duplicate=False)

    text = format_round_robin(run, log)

    lines = text.split("\n")
    assert lines[0] == (
        "Round-robin of amy, bob and cat: 4 matches to 1 point for each of 3 pairs, "
        "from seed 1."
    )
    assert "Results by pair, from the first-named bot's side" in lines
    assert any(line.startswith("amy v bob") for line in lines)
    assert any(line.startswith("amy v cat") for line in lines)
    assert not any(line.startswith("bob v cat") for line in lines)
    assert "Ranking by share of matches won, all pairs pooled" in lines
    assert text.endswith("not separated by this run.")


def test_a_pair_with_one_match_has_no_interval_and_a_pair_without_one_no_row() -> None:
    log = hand_log({("amy", "bob"): [True]})
    log = MatchLog(
        seed=log.seed,
        settings=log.settings,
        duplicate=log.duplicate,
        matches=log.matches,
        pairings=(*log.pairings, Pairing(first="amy", second="cat", seed=5)),
        played=log.played,
    )

    text = format_round_robin(plan(("amy", "bob", "cat"), duplicate=False), log)

    lines = text.split("\n")
    assert any(line.startswith("amy v bob") and "n/a" in line for line in lines)
    assert not any(line.startswith("amy v cat") for line in lines)


def test_the_report_of_a_run_that_played_nothing_says_so() -> None:
    log = MatchLog(
        seed=1,
        settings=ONE_POINT,
        duplicate=False,
        matches=4,
        pairings=(Pairing(first="amy", second="bob", seed=1),),
        played=(),
    )

    text = format_round_robin(plan(("amy", "bob"), duplicate=False), log)

    assert text.endswith("No match was completed.")


MONEY = MatchSettings(length=None, crawford=False, jacoby=False, max_cube=1)
"""Single money games without the cube."""


def money_log(results: dict[tuple[str, str], list[int]]) -> MatchLog:
    """Return a log of money games: each result is the first bot's points, signed."""
    played: list[PlayedMatch] = []
    pairings: list[Pairing] = []
    for number, ((first, second), points) in enumerate(results.items()):
        pairings.append(Pairing(first=first, second=second, seed=number))
        for index, signed in enumerate(points):
            side = Side.WHITE if index % 2 == 0 else Side.BLACK
            first_won = signed > 0
            winner = side if first_won else side.opponent
            game = GameRecord(
                index=0,
                first=side,
                winner=winner,
                level=WinLevel.SINGLE,
                points=abs(signed),
            )
            played.append(
                PlayedMatch(
                    order=len(played),
                    first=first,
                    second=second,
                    record=MatchRecord(
                        index=index,
                        first=side,
                        winner=winner,
                        first_score=max(signed, 0),
                        second_score=max(-signed, 0),
                        games=(game,),
                    ),
                )
            )
    return MatchLog(
        seed=1,
        settings=MONEY,
        duplicate=False,
        matches=max(len(points) for points in results.values()),
        pairings=tuple(pairings),
        played=tuple(played),
    )


def test_the_standings_of_money_games_count_the_points_each_game_won() -> None:
    log = money_log({("amy", "bob"): [2, 1, -1, 3]})

    amy, bob = standings(log)

    assert (amy.wins, amy.matches) == (3, 4)
    assert amy.points_per_match == 1.25
    assert bob.points_per_match == -1.25


def test_the_report_of_money_games_speaks_of_games_and_points_per_game() -> None:
    log = money_log({("amy", "bob"): [2, 1, -1, 3], ("amy", "cat"): [-2, 1, 1, -1]})
    run = plan(("amy", "bob", "cat"), matches=4, duplicate=False, settings=MONEY)

    text = format_round_robin(run, log)

    lines = text.split("\n")
    assert lines[0] == (
        "Round-robin of amy, bob and cat: 4 games for each of 3 pairs, from seed 1."
    )
    assert lines[1].startswith("Single money games without the cube; in each pair")
    assert "White in even games and Black in odd ones." in lines[1]
    assert lines[2] == "Each game has its own dice."
    assert "Results by pair, from the first-named bot's side" in lines
    assert "Ranking by share of games won, all pairs pooled" in lines
    header = next(line for line in lines if line.startswith("Pair"))
    assert "Games won" in header
    assert "Points per game" in header
    amy_bob = next(line for line in lines if line.startswith("amy v bob"))
    assert "3 of 4" in amy_bob
    assert "+1.250" in amy_bob
    assert "Points per game: the points each bot won less the points" in text


def test_duplicate_money_games_say_their_dice_are_shared_in_pairs() -> None:
    log = money_log({("amy", "bob"): [1, -1]})

    text = format_round_robin(plan(("amy", "bob"), matches=2, settings=MONEY), log)

    assert (
        "Each pair of games has the same dice, with the sides swapped."
        in text.split("\n")
    )
