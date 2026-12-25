"""The ``backgammon-arena`` command with rules: matches, the cube, and their log."""

import io
import json
import random
import re
from pathlib import Path

import pytest
from ai_test_arena import InterruptingPolicy

from backgammon_ai.agent import Agent
from backgammon_ai.arena.cli import main
from backgammon_ai.arena.registry import REGISTRY, AgentBot, PolicyBot, Registry
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.policies import RandomPolicy
from backgammon_ai.policy import Policy

GOLDEN = Path(__file__).parent / "golden"
"""Reports that BG-31's command printed before matches existed (BG-57)."""

MATCH_TIMING = re.compile(
    r"\d+ matches? \(\d+ games?\) in \d+\.\d s: [\d,]+\.\d matches per second\.\n"
)
"""The line the command writes to standard error after a series of matches."""


def run_cli(*argv: str, registry: Registry = REGISTRY) -> tuple[int, str, str]:
    """Run the command with ``argv``; return its status, its output and its errors."""
    stdout, stderr = io.StringIO(), io.StringIO()
    status = main(
        list(argv),
        registry=registry,
        stdin=io.StringIO(),
        stdout=stdout,
        stderr=stderr,
    )
    return status, stdout.getvalue(), stderr.getvalue()


def stopping_registry(*, good_units: int) -> Registry:
    """Return a registry whose bot builds well for some units, then stops the run."""
    built: list[int] = []

    def build(source: random.Random) -> Policy:
        built.append(1)
        policy = RandomPolicy(source)
        return policy if len(built) <= good_units else InterruptingPolicy(policy, 3)

    return REGISTRY.with_bot(
        PolicyBot(name="stopper", summary="Interrupted midway.", build=build)
    )


def test_the_report_of_single_money_games_is_what_it_was_before_matches() -> None:
    status, output, _ = run_cli("heuristic", "random", "--games", "200", "--seed", "1")

    assert status == 0
    golden = GOLDEN / "arena_heuristic_random_200_seed1.txt"
    assert output == golden.read_text(encoding="utf-8")


def test_the_report_of_duplicate_money_games_is_what_it_was_before_matches() -> None:
    status, output, _ = run_cli(
        "heuristic", "pubeval", "--games", "100", "--seed", "3", "--duplicate"
    )

    assert status == 0
    golden = GOLDEN / "arena_heuristic_pubeval_100_seed3_duplicate.txt"
    assert output == golden.read_text(encoding="utf-8")


def test_a_series_of_matches_reports_matches_won_and_points_per_match() -> None:
    status, output, errors = run_cli(
        "random", "random", "--length", "3", "--games", "4", "--seed", "1"
    )

    assert status == 0
    lines = output.split("\n")
    assert lines[0] == (
        "random (1) against random (2): 4 matches to 3 points from seed 1."
    )
    assert lines[1].startswith("Matches to 3 points without the cube; ")
    assert "Matches won" in output
    assert "\nPoints per match for random (1): " in output
    assert output.endswith("Points intervals: normal approximation over 4 matches.\n")
    assert MATCH_TIMING.fullmatch(errors)


def test_matches_is_another_name_for_games() -> None:
    argv = ("random", "random", "--length", "1", "--seed", "1")

    assert run_cli(*argv, "--matches", "2")[1] == run_cli(*argv, "--games", "2")[1]


def test_without_a_count_a_series_plays_twenty_matches() -> None:
    _, output, _ = run_cli(
        "stopper", "random", "--length", "1", registry=stopping_registry(good_units=0)
    )

    assert "Stopped after 0 complete matches of 20.\n" in output


def test_matches_with_the_cube_say_how_far_the_cube_goes() -> None:
    argv = ("random", "random", "--length", "3", "--cube", "--games", "2")
    _, output, _ = run_cli(*argv, "--seed", "1")
    _, limited, _ = run_cli(*argv, "--max-cube", "4", "--seed", "1")

    assert "Matches to 3 points with the cube up to 64 and the Crawford rule;" in output
    assert "Matches to 3 points with the cube up to 4 and the Crawford rule;" in limited


def test_the_same_seed_prints_the_same_report_of_matches() -> None:
    argv = ("heuristic", "pubeval", "--length", "1", "--cube", "--games", "4")
    once = run_cli(*argv, "--seed", "9", "--duplicate")
    again = run_cli(*argv, "--seed", "9", "--duplicate")

    assert once[1] == again[1]
    assert "Each pair of matches has the same dice in every game" in once[1]
    assert "over 2 pairs." in once[1]


def test_money_games_with_the_cube_say_so_and_can_use_the_jacoby_rule() -> None:
    argv = ("random", "random", "--cube", "--games", "4", "--seed", "2")
    _, plain, _ = run_cli(*argv)
    _, jacoby, _ = run_cli(*argv, "--jacoby")

    assert (
        "Money games with the cube up to 64, without the Jacoby rule; "
        "the players take turns at White."
    ) in plain
    assert "Money games with the cube up to 64, with the Jacoby rule;" in jacoby


def test_a_series_of_matches_writes_its_log_when_asked(tmp_path: Path) -> None:
    path = tmp_path / "matches.json"

    status, output, _ = run_cli(
        *("random", "heuristic", "--length", "1", "--games", "4", "--seed", "2"),
        *("--json", str(path)),
    )

    document = json.loads(path.read_text(encoding="utf-8"))
    assert status == 0
    assert "4 matches to 1 point" in output
    assert document["version"] == 1
    assert document["bots"] == ["random", "heuristic"]
    assert document["pairs"] == [{"first": "random", "second": "heuristic", "seed": 2}]
    assert [match["order"] for match in document["matches"]] == [0, 1, 2, 3]
    assert {match["winner"] for match in document["matches"]} <= {"random", "heuristic"}


def test_the_log_of_the_same_run_is_the_same_file(tmp_path: Path) -> None:
    files = []
    for name in ("one.json", "two.json"):
        path = tmp_path / name
        run_cli(
            *("random", "random", "--length", "3", "--games", "4", "--seed", "5"),
            *("--json", str(path)),
        )
        files.append(path.read_bytes())

    assert files[0] == files[1]
    assert b"random (1)" in files[0]


def test_a_log_that_cannot_be_written_is_a_usage_error(tmp_path: Path) -> None:
    path = tmp_path / "missing" / "matches.json"

    status, output, errors = run_cli(
        *("random", "random", "--length", "1", "--games", "2"), "--json", str(path)
    )

    assert status == 2
    assert "random (1) against random (2): 2 matches" in output
    assert "backgammon-arena: error: cannot write" in errors


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["random", "random", "--max-cube", "4"], "--max-cube needs --cube"),
        (["random", "random", "--cube", "--max-cube", "3"], "power of two"),
        (["random", "random", "--cube", "--max-cube", "1"], "power of two"),
        (["random", "random", "--jacoby"], "--jacoby is for money games"),
        (
            ["random", "random", "--cube", "--jacoby", "--length", "3"],
            "--jacoby is for money games",
        ),
        (["random", "random", "--length", "0"], "a positive whole number"),
        (["random", "random", "--json", "x.json"], "--json needs --length"),
        (
            ["random", "random", "--length", "3", "--games", "3", "--duplicate"],
            "plays the matches in pairs",
        ),
        (["human", "random", "--length", "3"], "a person plays single money games"),
        (["human", "random", "--cube"], "a person plays single money games"),
    ],
    ids=[
        "max-cube-without-cube",
        "max-cube-not-a-power",
        "max-cube-one",
        "jacoby-without-cube",
        "jacoby-in-a-match",
        "no-length",
        "json-without-length",
        "odd-matches",
        "person-in-a-match",
        "person-with-the-cube",
    ],
)
def test_options_that_do_not_go_together_are_usage_errors(
    argv: list[str], message: str
) -> None:
    status, output, errors = run_cli(*argv)

    assert status == 2
    assert output == ""
    assert message in errors


def test_an_interrupted_series_of_matches_reports_the_matches_finished() -> None:
    status, output, errors = run_cli(
        *("stopper", "random", "--length", "1", "--games", "5", "--seed", "5"),
        registry=stopping_registry(good_units=2),
    )

    assert status == 130
    assert "Stopped after 2 complete matches of 5.\n" in output
    assert "stopper against random: 2 matches to 1 point from seed 5." in output
    assert MATCH_TIMING.fullmatch(errors)


def test_an_interrupted_duplicate_series_keeps_whole_pairs_only() -> None:
    status, output, _ = run_cli(
        *("stopper", "random", "--length", "1", "--games", "6", "--duplicate"),
        *("--seed", "5"),
        registry=stopping_registry(good_units=1),
    )

    assert status == 130
    assert "Stopped after 2 complete matches of 6.\n" in output
    assert "over 1 pair." not in output


def test_an_interrupted_series_with_no_match_finished_says_so() -> None:
    status, output, errors = run_cli(
        *("stopper", "random", "--length", "1", "--games", "1", "--seed", "5"),
        registry=stopping_registry(good_units=0),
    )

    assert status == 130
    assert output.endswith(
        "Stopped after 0 complete matches of 1.\nNo match was completed.\n"
    )
    assert errors == ""


def test_an_unavailable_bot_is_a_usage_error_for_matches_too() -> None:
    def build(_source: random.Random) -> Agent:
        msg = "the bot needs its key"
        raise InvalidConfigurationError(msg)

    keyless = AgentBot(name="keyless", summary="Needs a key.", build=build)

    status, _, errors = run_cli(
        *("keyless", "random", "--length", "1", "--games", "2"),
        registry=REGISTRY.with_bot(keyless),
    )

    assert status == 2
    assert "backgammon-arena: error: the bot needs its key" in errors


def test_the_help_names_the_round_robin_and_the_match_options() -> None:
    _, output, _ = run_cli("--help")

    assert "backgammon-arena roundrobin --help" in output
    for option in (
        "--length",
        "--cube",
        "--max-cube",
        "--jacoby",
        "--json",
        "--matches",
    ):
        assert option in output
