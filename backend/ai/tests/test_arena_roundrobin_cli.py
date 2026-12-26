"""The ``backgammon-arena roundrobin`` command, run through ``main``."""

import io
import json
import random
import re
from pathlib import Path

import pytest
from ai_test_arena import InlineAgent, InterruptingPolicy

from backgammon_ai.arena.cli import main
from backgammon_ai.arena.registry import REGISTRY, AgentBot, PolicyBot, Registry
from backgammon_ai.policies import RandomPolicy
from backgammon_ai.policy import Policy

TIMING = re.compile(
    r"\d+ matches \(\d+ games\) in \d+\.\d s with \d+ workers?: "
    r"[\d,]+\.\d matches per second\.\n"
)
"""The line the command writes to standard error after a run."""

QUICK = ("random", "heuristic", "pubeval")
"""Three built-in bots whose 1-point matches take a fraction of a second."""


def run_cli(*argv: str, registry: Registry = REGISTRY) -> tuple[int, str, str]:
    """Run ``backgammon-arena roundrobin`` with ``argv``: status, output, errors."""
    stdout, stderr = io.StringIO(), io.StringIO()
    status = main(
        ["roundrobin", *argv],
        registry=registry,
        stdin=io.StringIO(),
        stdout=stdout,
        stderr=stderr,
    )
    return status, stdout.getvalue(), stderr.getvalue()


def quick(*extra: str) -> tuple[int, str, str]:
    """Run a small round-robin of the quick bots, one worker unless told."""
    return run_cli(*QUICK, *("--length", "1", "--matches", "4", "--seed", "1"), *extra)


def test_a_round_robin_reports_each_pair_and_ranks_the_bots() -> None:
    status, output, errors = quick("--duplicate", "--workers", "1")

    assert status == 0
    lines = output.split("\n")
    assert lines[0] == (
        "Round-robin of random, heuristic and pubeval: 4 matches to 1 point for each "
        "of 3 pairs, from seed 1."
    )
    assert "Results by pair, from the first-named bot's side" in lines
    assert "Ranking by share of matches won, all pairs pooled" in lines
    for pair in ("random v heuristic", "random v pubeval", "heuristic v pubeval"):
        assert any(line.startswith(pair) for line in lines)
    ranking = lines[lines.index("Ranking by share of matches won, all pairs pooled") :]
    assert [line.split()[1] for line in ranking[2:5]].count("random") == 1
    assert TIMING.fullmatch(errors)
    assert errors.startswith("12 matches (")


def test_the_same_seed_prints_the_same_report_and_another_prints_another() -> None:
    once = quick("--workers", "1")
    again = quick("--workers", "1")
    other = run_cli(
        *QUICK, *("--length", "1", "--matches", "4", "--seed", "2", "--workers", "1")
    )

    assert once[1] == again[1]
    assert once[1] != other[1]


def test_the_number_of_workers_never_shows_in_the_report_or_the_log(
    tmp_path: Path,
) -> None:
    files = []
    outputs = []
    for workers in ("1", "2"):
        path = tmp_path / f"{workers}.json"
        _, output, errors = quick(
            "--duplicate", "--workers", workers, "--json", str(path)
        )
        files.append(path.read_bytes())
        outputs.append(output)
        assert f"with {workers} worker" in errors

    assert outputs[0] == outputs[1]
    assert files[0] == files[1]


def test_the_log_lists_every_match_in_schedule_order(tmp_path: Path) -> None:
    path = tmp_path / "log.json"

    quick("--duplicate", "--workers", "1", "--json", str(path))

    document = json.loads(path.read_text(encoding="utf-8"))
    assert document["version"] == 1
    assert (document["length"], document["max_cube"], document["duplicate"]) == (
        1,
        1,
        True,
    )
    assert document["bots"] == list(QUICK)
    assert len(document["pairs"]) == 3
    assert [match["order"] for match in document["matches"]] == list(range(12))


def test_a_round_robin_plays_matches_to_five_points_with_the_cube_when_asked() -> None:
    _, output, _ = run_cli(
        "random", "random-too", "--cube", "--matches", "2", "--seed", "1",
        registry=REGISTRY.with_bot(
            PolicyBot(name="random-too", summary="At random.", build=RandomPolicy)
        ),
    )  # fmt: skip

    assert "2 matches to 5 points for each of 1 pair" in output
    assert "Matches to 5 points with the cube up to 64 and the Crawford rule;" in output


def test_without_a_count_each_pair_plays_twenty_matches() -> None:
    _, output, _ = run_cli(*QUICK, "--length", "1", "--workers", "1", "--duplicate")

    assert "20 matches to 1 point for each of 3 pairs" in output


MONEY_TIMING = re.compile(
    r"\d+ games in \d+\.\d s with \d+ workers?: [\d,]+\.\d games per second\.\n"
)
"""The line a round-robin of money games writes to standard error."""


def test_a_money_round_robin_plays_single_games_in_duplicate_pairs() -> None:
    status, output, errors = run_cli(
        *QUICK, "--money", "--games", "4", "--seed", "1", "--duplicate",
        "--workers", "1",
    )  # fmt: skip

    assert status == 0
    lines = output.split("\n")
    assert lines[0] == (
        "Round-robin of random, heuristic and pubeval: 4 games for each of 3 pairs, "
        "from seed 1."
    )
    assert lines[1].startswith("Single money games without the cube; in each pair")
    assert "Ranking by share of games won, all pairs pooled" in lines
    assert MONEY_TIMING.fullmatch(errors)
    assert errors.startswith("12 games in ")


def test_a_money_round_robin_writes_a_log_without_a_length(tmp_path: Path) -> None:
    path = tmp_path / "log.json"

    status, _, _ = run_cli(
        "random", "heuristic", "--money", "--games", "2", "--seed", "1",
        "--workers", "1", "--json", str(path),
    )  # fmt: skip

    assert status == 0
    log = json.loads(path.read_text(encoding="utf-8"))
    assert log["length"] is None
    assert log["matches_per_pair"] == 2
    assert [entry["games"] for entry in log["matches"]] == [1, 1]


def test_a_money_round_robin_plays_the_same_games_whatever_the_workers() -> None:
    once = run_cli(*QUICK, "--money", "--games", "4", "--seed", "3", "--workers", "1")
    twice = run_cli(*QUICK, "--money", "--games", "4", "--seed", "3", "--workers", "2")

    assert once[1] == twice[1]


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["random"], "at least two bots"),
        (["random", "random"], "more than once"),
        (["random", "gnubg"], "invalid choice: 'gnubg'"),
        (["random", "heuristic", "--matches", "3", "--duplicate"], "must be even"),
        (["random", "heuristic", "--workers", "0"], "a positive whole number"),
        (["random", "heuristic", "--max-cube", "4"], "--max-cube needs --cube"),
        (["random", "heuristic", "--jacoby"], "unrecognized arguments: --jacoby"),
        (["random", "heuristic", "--length", "0"], "a positive whole number"),
        (["random", "heuristic", "--money", "--length", "3"], "--money plays single"),
    ],
    ids=[
        "one-bot",
        "a-bot-twice",
        "unknown-bot",
        "odd-pairs",
        "no-worker",
        "max-cube-without-cube",
        "jacoby",
        "no-length",
        "money-and-length",
    ],
)
def test_a_usage_error_exits_with_status_2_and_says_why(
    argv: list[str], message: str
) -> None:
    status, output, errors = run_cli(*argv)

    assert status == 2
    assert output == ""
    assert message in errors


def test_the_help_lists_the_bots_but_not_the_person() -> None:
    status, output, _ = run_cli("--help")

    assert status == 0
    assert "usage: backgammon-arena roundrobin" in output
    assert re.search(r"^  random +Plays a legal play picked at random", output, re.M)
    assert not re.search(r"^  human ", output, re.M)
    for option in ("--workers", "--matches", "--length", "--cube", "--json"):
        assert option in output


def test_a_registry_of_your_own_plays_with_one_worker_without_being_told() -> None:
    registry = Registry(
        PolicyBot(name=name, summary="At random.", build=RandomPolicy)
        for name in ("amy", "bob")
    )

    status, output, errors = run_cli(
        "amy", "bob", "--length", "1", "--matches", "4", registry=registry
    )

    assert status == 0
    assert "amy v bob" in output
    assert "with 1 worker:" in errors


def test_more_workers_than_the_built_in_bots_can_serve_are_refused() -> None:
    registry = Registry(
        PolicyBot(name=name, summary="At random.", build=RandomPolicy)
        for name in ("amy", "bob")
    )

    status, output, errors = run_cli(
        "amy", "bob", "--workers", "2", "--matches", "4", registry=registry
    )

    assert status == 2
    assert output == ""
    assert (
        "backgammon-arena roundrobin: error: worker processes know the built-in"
        in errors
    )


def test_an_agent_that_asks_a_remote_model_plays_without_a_ledger() -> None:
    remote = AgentBot(
        name="remote",
        summary="Remote.",
        build=lambda source: InlineAgent(RandomPolicy(source)),
    )

    status, output, errors = run_cli(
        "random",
        "remote",
        "--length",
        "1",
        "--matches",
        "2",
        "--seed",
        "1",
        registry=REGISTRY.with_bot(remote),
    )

    assert status == 0
    assert "random v remote" in output
    assert "Spent" not in errors


def stopping_registry() -> Registry:
    """Return a registry whose first bot stops the run in its third unit."""
    built: list[int] = []

    def build(source: random.Random) -> Policy:
        built.append(1)
        policy = RandomPolicy(source)
        return policy if len(built) <= 2 else InterruptingPolicy(policy, 3)

    return Registry(
        [
            PolicyBot(name="stopper", summary="Interrupted midway.", build=build),
            PolicyBot(name="other", summary="At random.", build=RandomPolicy),
        ]
    )


def test_an_interrupted_round_robin_reports_the_matches_finished(
    tmp_path: Path,
) -> None:
    path = tmp_path / "log.json"

    status, output, errors = run_cli(
        *("stopper", "other", "--length", "1", "--matches", "6", "--seed", "3"),
        *("--json", str(path)),
        registry=stopping_registry(),
    )

    assert status == 130
    assert output.startswith("Stopped after 2 of 6 matches.\n")
    assert "stopper v other" in output
    assert errors.startswith("2 matches (")
    assert len(json.loads(path.read_text(encoding="utf-8"))["matches"]) == 2


def test_an_interrupted_round_robin_that_played_nothing_says_so() -> None:
    registry = Registry(
        [
            PolicyBot(
                name="stopper",
                summary="Interrupted at once.",
                build=lambda source: InterruptingPolicy(RandomPolicy(source), 0),
            ),
            PolicyBot(name="other", summary="At random.", build=RandomPolicy),
        ]
    )

    status, output, errors = run_cli(
        "stopper", "other", "--length", "1", "--matches", "2", registry=registry
    )

    assert status == 130
    assert output.startswith("Stopped after 0 of 2 matches.\n")
    assert output.endswith("No match was completed.\n")
    assert errors == ""


def test_a_log_that_cannot_be_written_is_a_usage_error(tmp_path: Path) -> None:
    path = tmp_path / "missing" / "log.json"

    status, output, errors = quick("--workers", "1", "--json", str(path))

    assert status == 2
    assert "Round-robin of random, heuristic and pubeval" in output
    assert "backgammon-arena roundrobin: error: cannot write" in errors
