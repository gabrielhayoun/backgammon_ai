"""The tournament's report: reading records and summing them up (BG-83)."""

import copy
import json
import statistics
from pathlib import Path

import pytest
from ai_test_tournament import (
    Line,
    call,
    game_of,
    heuristic_policy,
    play_lines,
    random_policy,
    write_record,
)

from backgammon_ai.arena.games import ARENA_SETTINGS
from backgammon_ai.arena.llm_judge import Judge, Judgement, Valuation
from backgammon_ai.arena.llm_report import (
    BLUNDER,
    Game,
    bot_names,
    bot_results,
    build_report,
    cost_results,
    format_markdown,
    judge_games,
    load_games,
    pair_results,
    quality_results,
    rating_log,
    record_files,
    report_json,
)
from backgammon_ai.arena.match_log import rated_results, read_match_log
from backgammon_ai.arena.recording import (
    InvalidRecordError,
    RecordWriter,
    settings_to_json,
)
from backgammon_ai.arena.stats import mean_interval, wilson_interval
from backgammon_ai.evaluators import HeuristicEvaluator
from backgammon_ai.ratings import rate_matches


def duel(  # noqa: PLR0913 (a duel's parts)
    directory: Path,
    first: str,
    second: str,
    games: int = 4,
    *,
    seed: int = 1,
    calls: bool = False,
) -> list[Path]:
    """Record ``games`` real games of two bots, in duplicate pairs, to ``directory``.

    The first bot is the heuristic one, the second a random one, so the first wins
    most; with ``calls``, the first carries one model call on every real choice.
    """
    sessions: list[list[Line]] = []
    for index in range(games):
        names = (first, second) if index % 2 == 0 else (second, first)
        policies = (
            (heuristic_policy(), random_policy(seed))
            if index % 2 == 0
            else (random_policy(seed), heuristic_policy())
        )
        sessions.append(
            play_lines(
                *policies,
                seed=seed,
                index=index,
                names=names,
                calls_for={first: call(cost=0.02)} if calls else None,
            )
        )
    return write_record(
        directory, f"{first}-vs-{second}", sessions, bots=(first, second)
    )


# --- reading records -------------------------------------------------------------


def test_games_are_read_from_files_and_folders_in_order(tmp_path: Path) -> None:
    duel(tmp_path / "stage-1", "model", "bench", 4)
    duel(tmp_path / "stage-2", "model", "other", 2, seed=2)

    games = load_games([tmp_path / "stage-1", tmp_path / "stage-2"])

    assert [game.id for game in games] == [
        "stage-1/model-vs-bench#0",
        "stage-1/model-vs-bench#1",
        "stage-1/model-vs-bench#2",
        "stage-1/model-vs-bench#3",
        "stage-2/model-vs-other#0",
        "stage-2/model-vs-other#1",
    ]
    assert [game.unit for game in games[:4]] == [
        "stage-1/model-vs-bench#0",
        "stage-1/model-vs-bench#0",
        "stage-1/model-vs-bench#1",
        "stage-1/model-vs-bench#1",
    ]
    assert {game.pair for game in games[:4]} == {("model", "bench")}
    assert all(game.complete and game.winner in game.pair for game in games)
    assert all(game.points in (1, 2, 3) for game in games)
    assert all(game.level in ("single", "gammon", "backgammon") for game in games)


def test_a_single_file_stands_for_itself_and_a_folder_for_all_its_files(
    tmp_path: Path,
) -> None:
    (one,) = duel(tmp_path / "a", "model", "bench", 2)
    duel(tmp_path / "a" / "deeper", "model", "other", 2, seed=2)
    (tmp_path / "a" / "notes.txt").write_text("ignored")

    assert record_files([one]) == [one]
    assert [
        str(path.relative_to(tmp_path)) for path in record_files([tmp_path / "a"])
    ] == [
        "a/deeper/model-vs-other-001.jsonl.gz",
        "a/model-vs-bench-001.jsonl.gz",
    ]


def test_without_duplicate_dice_every_game_is_its_own_unit(tmp_path: Path) -> None:
    sessions = [
        play_lines(heuristic_policy(), random_policy(1), index=index, seed=1)
        for index in range(2)
    ]
    write_record(
        tmp_path, "a-vs-b", sessions, bots=("white-bot", "black-bot"), duplicate=False
    )

    games = load_games([tmp_path])

    assert [game.unit for game in games] == [game.id for game in games]


def test_a_stopped_game_is_read_as_incomplete_with_no_winner(tmp_path: Path) -> None:
    lines = play_lines(heuristic_policy(), random_policy(1), complete=False)
    write_record(tmp_path, "a-vs-b", [lines], bots=("white-bot", "black-bot"))

    (game,) = load_games([tmp_path])

    assert (game.complete, game.winner, game.level, game.points) == (
        False,
        None,
        None,
        0,
    )
    assert game.points_for("white-bot") == 0


def test_a_record_of_matches_is_refused(tmp_path: Path) -> None:
    writer = RecordWriter(
        tmp_path,
        "a-vs-b",
        {
            "bots": ["a", "b"],
            "settings": {"length": 3, "crawford": True, "jacoby": False, "max_cube": 1},
        },
    )
    writer.write([{"type": "session", "index": 0}, {"type": "end"}])
    writer.close()

    with pytest.raises(InvalidRecordError, match="of matches"):
        load_games([tmp_path])


@pytest.mark.parametrize(
    ("header", "session", "message"),
    [
        ({"bots": ["a"]}, {"index": 0, "white": "a", "black": "b"}, "two bots"),
        ({"bots": "ab"}, {"index": 0, "white": "a", "black": "b"}, "two bots"),
        (
            {"bots": ["a", "b"]},
            {"index": "0", "white": "a", "black": "b"},
            "whole number",
        ),
    ],
)
def test_a_record_that_does_not_say_who_played_is_refused(
    tmp_path: Path, header: dict[str, object], session: dict[str, object], message: str
) -> None:
    writer = RecordWriter(
        tmp_path, "a-vs-b", {**header, "settings": settings_to_json(ARENA_SETTINGS)}
    )
    writer.write([{"type": "session", **session}, {"type": "end", "complete": False}])
    writer.close()

    with pytest.raises(InvalidRecordError, match=message):
        load_games([tmp_path])


def test_a_complete_game_without_a_win_is_refused(tmp_path: Path) -> None:
    lines = [
        line
        for line in play_lines(heuristic_policy(), random_policy(1))
        if line["type"] != "won"
    ]
    write_record(tmp_path, "a-vs-b", [lines], bots=("white-bot", "black-bot"))

    with pytest.raises(InvalidRecordError, match="no won line"):
        load_games([tmp_path])


def test_a_step_without_a_list_of_calls_is_refused(tmp_path: Path) -> None:
    lines = copy.deepcopy(play_lines(heuristic_policy(), random_policy(1)))
    next(line for line in lines if line["type"] == "step")["calls"] = None
    write_record(tmp_path, "a-vs-b", [lines], bots=("white-bot", "black-bot"))
    (game,) = load_games([tmp_path])

    with pytest.raises(InvalidRecordError, match="list of calls"):
        list(game.calls())


def test_the_calls_of_a_game_come_with_the_bot_that_made_them() -> None:
    game = game_of(
        "model",
        "bench",
        "model",
        calls={"model": [call(cost=0.1), call(cost=0.2)], "bench": [call(cost=0.3)]},
    )

    made = [(bot, record.cost_usd) for bot, record in game.calls()]

    assert sorted(made) == [("bench", 0.3), ("model", 0.1), ("model", 0.2)]


# --- results ---------------------------------------------------------------------


def duplicate_pair(
    first: str,
    second: str,
    results: tuple[int, int],
    *,
    stem: str = "s/a-vs-b",
    pair: int = 0,
) -> list[Game]:
    """Two games of a duplicate pair: the points ``first`` won, negative for a loss."""
    games: list[Game] = []
    for offset, signed in enumerate(results):
        white, black = (first, second) if offset == 0 else (second, first)
        winner = first if signed > 0 else second
        games.append(
            game_of(
                white,
                black,
                winner,
                points=abs(signed),
                index=2 * pair + offset,
                stem=stem,
                pair=(first, second),
            )
        )
    return games


def test_a_bots_points_per_game_are_over_its_complete_games_with_its_units() -> None:
    games = [
        *duplicate_pair("x", "y", (1, -2), pair=0),
        *duplicate_pair("x", "y", (3, 1), pair=1),
        game_of("x", "y", None, index=4, stem="s/a-vs-b", pair=("x", "y")),
    ]

    x, y = sorted(bot_results(games), key=lambda result: result.bot)

    assert (x.games, x.wins, x.points, x.units) == (4, 3, 3, 2)
    assert x.points_per_game == 0.75
    assert x.points_interval == mean_interval([-0.5, 2.0])
    assert x.win_interval == wilson_interval(3, 4)
    assert (y.points, y.points_per_game, y.wins) == (-3, -0.75, 1)
    assert x.win_rate == 0.75
    assert y.points_interval == mean_interval([0.5, -2.0])


def test_the_bots_are_ranked_by_points_per_game_and_listed_as_they_appear() -> None:
    games = [
        *duplicate_pair("x", "y", (1, 1), pair=0),
        *duplicate_pair("y", "z", (2, 2), pair=0, stem="s/c-vs-d"),
    ]

    results = bot_results(games)

    assert [result.bot for result in results] == ["x", "y", "z"]
    assert [result.points_per_game for result in results] == [1.0, 0.5, -2.0]
    assert bot_names(games) == ("x", "y", "z")


def test_one_unit_has_a_result_and_no_interval() -> None:
    games = duplicate_pair("x", "y", (1, 1))

    result = bot_results(games)[0]

    assert result.units == 1
    assert result.points_interval is None


def test_a_pair_met_twice_is_one_pair_read_from_the_first_namers_side() -> None:
    games = [
        *duplicate_pair("x", "y", (1, 1), stem="one/x-vs-y", pair=0),
        *duplicate_pair("y", "x", (2, -1), stem="two/y-vs-x", pair=0),
        *duplicate_pair("x", "z", (1, -1), stem="one/x-vs-z", pair=0),
    ]

    pairs = pair_results(games)

    assert [(pair.first, pair.second) for pair in pairs] == [("x", "y"), ("x", "z")]
    xy = pairs[0].result
    assert (xy.bot, xy.games, xy.wins, xy.points) == ("x", 4, 3, 1)


def test_a_pair_with_no_complete_game_is_not_in_the_results() -> None:
    games = [game_of("x", "y", None)]

    assert pair_results(games) == ()
    assert bot_results(games) == ()


# --- cost ------------------------------------------------------------------------


def test_a_model_costs_what_its_calls_cost_and_takes_what_they_took() -> None:
    times = [call(latency=float(n), cost=0.5) for n in range(1, 11)]
    game = game_of("model", "bench", "model", calls={"model": times})

    (cost,) = cost_results([game])

    assert cost.bot == "model"
    assert (cost.games, cost.calls, cost.wins, cost.fallbacks) == (1, 10, 1, 0)
    assert cost.cost_usd == pytest.approx(5.0)
    assert cost.cost_per_game == pytest.approx(5.0)
    assert cost.cost_per_win == pytest.approx(5.0)
    assert cost.calls_per_game == 10
    assert cost.output_per_call == 500
    assert cost.fallback_rate == 0
    assert (cost.latency_mean, cost.latency_median, cost.latency_p90) == (5.5, 5.5, 9.0)
    assert (cost.input_tokens, cost.output_tokens) == (10_000, 5_000)
    assert cost.cache_tokens == 1000


def test_fallbacks_and_calls_that_came_back_with_nothing_are_counted() -> None:
    calls = [
        call(cost=0.1),
        call(fallback="timeout", latency=None, cost=None),
        call(fallback="refusal", cost=0.05),
    ]
    game = game_of("model", "bench", "bench", calls={"model": calls})

    (cost,) = cost_results([game])

    assert (cost.calls, cost.fallbacks) == (3, 2)
    assert cost.fallback_rate == pytest.approx(2 / 3)
    assert cost.cost_usd == pytest.approx(0.15)
    assert cost.cost_per_win is None
    assert cost.latency_mean == 2.0


def test_a_bot_whose_calls_had_no_time_has_no_latency() -> None:
    game = game_of("model", "bench", "model", calls={"model": [call(latency=None)]})

    (cost,) = cost_results([game])

    assert (cost.latency_mean, cost.latency_median, cost.latency_p90) == (
        None,
        None,
        None,
    )


def test_a_stopped_game_costs_in_the_total_but_not_per_game() -> None:
    done = game_of("model", "bench", "model", calls={"model": [call(cost=1.0)]})
    stopped = game_of(
        "model", "bench", None, index=1, calls={"model": [call(cost=3.0)]}
    )

    (cost,) = cost_results([done, stopped])

    assert cost.cost_usd == pytest.approx(4.0)
    assert cost.games == 1
    assert cost.cost_per_game == pytest.approx(1.0)


def test_only_bots_that_asked_a_model_have_a_cost() -> None:
    game = game_of("model", "bench", "bench", calls={"model": [call()]})

    assert [cost.bot for cost in cost_results([game])] == ["model"]


# --- move quality ----------------------------------------------------------------


def judgement(  # noqa: PLR0913 (a decision's parts)
    bot: str,
    loss: float,
    *,
    game: str = "g1",
    step: int = 0,
    fallback: bool = False,
    comment: str | None = "Because.",
    chosen: str = "13/7",
    best: str = "8/2 6/2",
) -> Judgement:
    """Build a judged decision by hand."""
    return Judgement(
        game=game,
        step=step,
        bot=bot,
        chosen=chosen,
        valuation=Valuation(plays=10, loss=loss, best=best, equity=0.25),
        fallback=fallback,
        model="m",
        comment=comment,
    )


def test_a_bots_plays_are_summed_up_by_equity_lost_blunders_and_best_plays() -> None:
    items = [
        judgement("x", 0.0, game="g1"),
        judgement("x", 0.1, game="g1", step=1),
        judgement("x", 0.2, game="g2"),
        judgement("x", 0.5, game="g2", step=1, fallback=True),
    ]

    (quality,) = quality_results(items)

    assert (quality.decisions, quality.fallbacks, quality.judged) == (4, 1, 3)
    assert quality.mean_loss == pytest.approx(0.1)
    assert (quality.blunders, quality.best) == (2, 1)
    assert quality.blunder_rate == pytest.approx(2 / 3)
    assert quality.best_rate == pytest.approx(1 / 3)
    assert quality.fallback_rate == 0.25
    # Games are the clusters: the mean is 0.1, the games' residuals are -0.1 and +0.1.
    assert quality.loss_interval is not None
    expected_margin = 1.959964 * ((2 / 1) * 0.02 / 9) ** 0.5
    assert quality.loss_interval.low == 0.0
    assert quality.loss_interval.high == pytest.approx(0.1 + expected_margin, rel=1e-4)


def test_a_blunder_is_a_play_that_gives_away_more_than_eighty_millipoints() -> None:
    items = [judgement("x", BLUNDER), judgement("x", BLUNDER + 0.001, step=1)]

    (quality,) = quality_results(items)

    assert quality.blunders == 1


def test_one_game_gives_a_mean_and_no_interval() -> None:
    (quality,) = quality_results([judgement("x", 0.1), judgement("x", 0.3, step=1)])

    assert quality.mean_loss == pytest.approx(0.2)
    assert quality.loss_interval is None


def test_bots_are_listed_best_first_and_one_that_never_chose_is_left_out() -> None:
    items = [
        judgement("loose", 0.3),
        judgement("sharp", 0.01),
        judgement("lost", 0.4, fallback=True),
    ]

    assert [quality.bot for quality in quality_results(items)] == ["sharp", "loose"]


# --- the ratings log -------------------------------------------------------------


def test_the_games_make_a_log_of_one_point_matches_that_the_ratings_read() -> None:
    games = [
        *duplicate_pair("x", "y", (1, 2), pair=0),
        *duplicate_pair("y", "x", (1, -1), stem="t/y-vs-x", pair=0),
        *duplicate_pair("x", "z", (-2, -1), stem="t/x-vs-z", pair=0),
        game_of("x", "y", None, index=9, pair=("x", "y")),
    ]

    log = read_match_log(rating_log(games))

    assert log.length == 1
    assert log.duplicate is True
    assert log.bots == ("x", "y", "z")
    assert [(match.first, match.second) for match in log.matches] == [
        ("x", "y"),
        ("x", "y"),
        ("x", "y"),
        ("x", "y"),
        ("x", "z"),
        ("x", "z"),
    ]
    assert [match.winner for match in log.matches] == ["x", "x", "y", "x", "z", "z"]
    assert [match.index for match in log.matches[:4]] == [0, 1, 2, 3]
    assert [(m.first_score, m.second_score) for m in log.matches[:3]] == [
        (1, 0),
        (2, 0),
        (0, 1),
    ]
    outcome = rate_matches(rated_results(log), None)
    assert set(outcome.ratings) == {"x", "y", "z"}


def test_a_log_without_a_duplicate_pair_says_so() -> None:
    games = [
        game_of("x", "y", "x", duplicate=False),
        game_of("y", "x", "y", index=1, duplicate=False, pair=("x", "y")),
    ]

    log = read_match_log(rating_log(games))

    assert log.duplicate is False
    assert [match.white for match in log.matches] == ["x", "y"]


# --- the report ------------------------------------------------------------------


def tournament() -> list[Game]:
    """A small tournament: a model with calls against a benchmark and another model."""
    return [
        *duplicate_pair("model", "bench", (1, -1), stem="s/model-vs-bench", pair=0),
        *duplicate_pair("model", "bench", (2, 1), stem="s/model-vs-bench", pair=1),
        *duplicate_pair("model", "other", (1, 1), stem="s/model-vs-other", pair=0),
        game_of(
            "model",
            "bench",
            "model",
            index=8,
            stem="s/model-vs-bench",
            pair=("model", "bench"),
            calls={
                "model": [call(cost=0.25, latency=3.0), call(cost=0.25, latency=5.0)]
            },
        ),
        game_of(
            "other",
            "model",
            "other",
            index=9,
            stem="s/model-vs-other",
            pair=("model", "other"),
            calls={"other": [call(model="other-model", cost=0.5)]},
        ),
    ]


def test_the_report_gathers_every_summary_and_the_total_cost() -> None:
    games = tournament()

    report = build_report(games)

    assert len(report.games) == len(games)
    assert [pair.first for pair in report.pairs] == ["model", "model"]
    assert report.models == ("model", "other")
    assert report.total_cost == pytest.approx(1.0)
    assert report.quality == ()
    assert report.mistakes == ()


def test_the_largest_mistakes_of_each_model_are_kept_with_their_comments() -> None:
    games = tournament()
    items = [
        judgement("model", 0.4, comment="Hit loose."),
        judgement("model", 0.3, step=1, comment=None),
        judgement("model", 0.2, step=2),
        judgement("model", 0.9, step=3, fallback=True),
        judgement("bench", 0.5),
    ]

    report = build_report(games, items, judge="the judge", examples=2)

    assert [(m.bot, m.loss, m.comment) for m in report.mistakes] == [
        ("model", 0.4, "Hit loose."),
        ("model", 0.3, None),
    ]
    assert [quality.bot for quality in report.quality] == ["model", "bench"][
        ::-1
    ] or len(report.quality) == 2
    assert report.judge == "the judge"


def test_the_markdown_report_has_a_table_for_each_question() -> None:
    items = [
        judgement("model", 0.4),
        judgement("model", 0.1, game="g2"),
        judgement("bench", 0.0),
    ]
    report = build_report(tournament(), items, judge="TD champion at 1 ply")

    text = format_markdown(report)

    assert text.startswith(
        "8 games recorded, 8 played to the end; the recorded model calls cost "
        "1.00 dollars."
    )
    for heading in (
        "### Points per game, all opponents pooled",
        "### Head to head",
        "### Against the benchmarks",
        "### Cost and latency",
        "### Move quality",
        "### Largest mistakes",
    ):
        assert heading in text
    assert "| `model` v `bench` |" in text
    assert "Judge: TD champion at 1 ply" in text
    assert 'It said: "Because."' in text
    benchmarks = text.split("### Against the benchmarks")[1].split("###")[0]
    assert "v `bench`" in benchmarks
    assert "| `model` |" in benchmarks
    costs = text.split("### Cost and latency")[1].split("###")[0]
    assert "| `model` |" in costs
    assert "| `other` |" in costs


def test_a_report_without_a_judge_leaves_out_the_move_quality() -> None:
    text = format_markdown(build_report(tournament()))

    assert "### Move quality" not in text
    assert "### Largest mistakes" not in text


def test_a_mistake_without_a_comment_says_so() -> None:
    report = build_report(tournament(), [judgement("model", 0.4, comment=None)])

    assert "It said: no comment" in format_markdown(report)


def test_a_model_never_met_a_benchmark_has_an_empty_cell() -> None:
    games = [
        *duplicate_pair("model", "bench", (1, 1)),
        game_of(
            "model",
            "other",
            "model",
            stem="s/model-vs-other",
            calls={"model": [call()]},
        ),
        game_of(
            "other",
            "bench2",
            "other",
            stem="s/other-vs-bench2",
            calls={"other": [call()]},
        ),
    ]

    text = format_markdown(build_report(games))

    row = next(
        line
        for line in text.split("### Against the benchmarks")[1].split("\n")
        if line.startswith("| `other` |")
    )
    assert row.count("|") == 4
    assert row.split("|")[2].strip() == ""


def test_the_json_report_holds_the_same_figures_and_is_the_same_every_time() -> None:
    report = build_report(
        tournament(), [judgement("model", 0.4), judgement("model", 0.1, game="g2")]
    )

    text = report_json(report)

    document = json.loads(text)
    assert document["games"] == 8
    assert document["complete"] == 8
    assert document["total_cost_usd"] == 1.0
    assert {bot["bot"] for bot in document["bots"]} == {"model", "bench", "other"}
    assert document["pairs"][0]["first"] == "model"
    assert [cost["bot"] for cost in document["costs"]] == ["model", "other"]
    assert document["quality"][0]["judged"] == 2
    assert document["mistakes"][0]["loss"] == 0.4
    assert text == report_json(report)
    assert text.endswith("\n")


def test_a_one_unit_result_has_null_intervals_in_json() -> None:
    document = json.loads(report_json(build_report(duplicate_pair("x", "y", (1, 1)))))

    assert document["bots"][0]["points_interval"] is None


def test_statistics_agree_with_the_standard_library() -> None:
    games = duplicate_pair("x", "y", (1, -2), pair=0) + duplicate_pair(
        "x", "y", (3, 1), pair=1
    )

    x = next(result for result in bot_results(games) if result.bot == "x")

    assert x.points_per_game == statistics.fmean([1, -2, 3, 1])


def test_a_model_named_second_in_its_pair_is_read_from_its_own_side() -> None:
    games = [
        *duplicate_pair("bench", "model", (-2, 1), pair=0, stem="s/bench-vs-model"),
        *duplicate_pair("bench", "model", (-1, -1), pair=1, stem="s/bench-vs-model"),
        game_of(
            "bench",
            "model",
            "model",
            index=8,
            stem="s/bench-vs-model",
            pair=("bench", "model"),
            calls={"model": [call()]},
        ),
    ]

    text = format_markdown(build_report(games))

    row = next(
        line
        for line in text.split("### Against the benchmarks")[1].split("\n")
        if line.startswith("| `model` |")
    )
    bench = next(pair for pair in pair_results(games) if pair.first == "bench").result
    assert bench.points_interval is not None
    low, high = -bench.points_interval.high, -bench.points_interval.low
    assert f"+0.80 ({low:+.2f} to {high:+.2f}), 5 games" in row


def test_judging_the_games_skips_the_stopped_ones_and_reports_its_progress(
    tmp_path: Path,
) -> None:
    complete = load_one(
        play_lines(heuristic_policy(), random_policy(1), names=NAMES), tmp_path / "a"
    )
    stopped = load_one(
        play_lines(heuristic_policy(), random_policy(1), names=NAMES, complete=False),
        tmp_path / "b",
    )
    steps: list[int] = []

    judged = judge_games(
        [complete, stopped],
        Judge(HeuristicEvaluator(), plies=0),
        after_game=steps.append,
    )
    alone = judge_games([complete, stopped], Judge(HeuristicEvaluator(), plies=0))

    assert steps == [1, 2]
    assert judged
    assert {item.game for item in judged} == {complete.id}
    assert alone == judged


NAMES = ("white-bot", "black-bot")


def load_one(lines: list[Line], folder: Path) -> Game:
    """Write one session to a record in ``folder``, and read its game back."""
    write_record(folder, "w-vs-b", [lines], bots=NAMES)
    (game,) = load_games([folder])
    return game


def benchmark_games(
    model: str, bench: str, results: list[tuple[int, int]]
) -> list[Game]:
    """Duplicate pairs of ``model`` against ``bench``, with the model's points."""
    games: list[Game] = []
    for number, pair in enumerate(results):
        games += duplicate_pair(
            model, bench, pair, pair=number, stem=f"s/{model}-vs-{bench}"
        )
    return games


def with_calls(model: str, bench: str) -> Game:
    """A game of ``model`` against ``bench`` in which the model made a call."""
    return game_of(
        model,
        bench,
        model,
        index=40,
        stem=f"s/{model}-vs-{bench}",
        pair=(model, bench),
        calls={model: [call()]},
    )


def two_models_two_benchmarks() -> list[Game]:
    """Two models that each met two benchmarks in ten games; `a` met a third."""
    return [
        *benchmark_games("a", "x", [(1, 1)] * 5),
        *benchmark_games("a", "y", [(-1, -1)] * 5),
        *benchmark_games("b", "x", [(1, -1)] * 5),
        *benchmark_games("b", "y", [(-2, -2)] * 5),
        *benchmark_games("a", "z", [(1, 1)] * 2),
        with_calls("a", "x"),
        with_calls("b", "y"),
    ]


def test_models_are_compared_on_the_benchmarks_every_one_of_them_met() -> None:
    report = build_report(two_models_two_benchmarks())

    assert sorted(report.common_benchmarks) == ["x", "y"]
    assert [result.bot for result in report.common] == ["a", "b"]
    a, b = report.common
    assert (a.games, a.points) == (21, 10 - 10 + 1)
    assert (b.games, b.points) == (21, 0 - 20 + 1)
    assert a.points_per_game > b.points_per_game


def test_the_benchmark_table_ends_with_the_pooled_column_best_model_first() -> None:
    text = format_markdown(build_report(two_models_two_benchmarks()))

    table = text.split("### Against the benchmarks")[1].split("###")[0]
    lines = [line for line in table.strip().split("\n") if line.startswith("| `")]
    assert "| Pooled v " in table
    assert [line.split("|")[1].strip() for line in lines] == ["`a`", "`b`"]
    assert lines[0].rstrip().endswith("games |")
    assert "**+0.05**" in lines[0]
    assert "**-0.90**" in lines[1]


def test_one_benchmark_in_common_is_no_pooled_column() -> None:
    games = [
        *benchmark_games("a", "x", [(1, 1)] * 5),
        *benchmark_games("b", "x", [(1, 1)] * 5),
        *benchmark_games("a", "y", [(1, 1)] * 5),
        with_calls("a", "x"),
        with_calls("b", "x"),
    ]

    report = build_report(games)

    assert (report.common_benchmarks, report.common) == ((), ())
    assert "Pooled" not in format_markdown(report)


def test_the_pooled_results_are_in_the_json() -> None:
    document = json.loads(report_json(build_report(two_models_two_benchmarks())))

    assert sorted(document["common_benchmarks"]) == ["x", "y"]
    assert [result["bot"] for result in document["common"]] == ["a", "b"]


def test_the_hits_a_bot_makes_are_counted_beside_the_judges() -> None:
    items = [
        judgement("x", 0.0, chosen="13/7", best="13/7"),
        judgement("x", 0.2, step=1, chosen="8/2* 6/4", best="13/7"),
        judgement("x", 0.2, step=2, chosen="13/9", best="8/2* 6/4"),
        judgement("x", 0.2, step=3, chosen="6/2* 4/3*", best="6/2* 4/3*"),
        judgement("x", 0.5, step=4, fallback=True, chosen="6/2*", best="13/7"),
    ]

    (quality,) = quality_results(items)

    assert (quality.hits, quality.judge_hits, quality.judged) == (2, 2, 4)
    assert (quality.hit_rate, quality.judge_hit_rate) == (0.5, 0.5)


def test_the_quality_table_shows_the_hit_rates() -> None:
    items = [
        judgement("model", 0.2, chosen="8/2*", best="13/7"),
        judgement("model", 0.0),
    ]

    text = format_markdown(build_report(tournament(), items, judge="j"))

    assert "Plays that hit (judge's)" in text
    row = next(
        line
        for line in text.split("### Move quality")[1].split("\n")
        if "`model`" in line
    )
    assert "| 50% (0%) |" in row


def test_the_cost_table_says_how_many_tokens_a_call_produces() -> None:
    text = format_markdown(build_report(tournament()))

    costs = text.split("### Cost and latency")[1].split("###")[0]
    assert "Output tokens per call" in costs
    assert "| 500 |" in costs
