"""The ``backgammon-arena`` command line, run through ``main`` with scripted streams."""

import io
import random
import re

import pytest
from ai_test_arena import CountingPolicy, InlineAgent, InterruptingPolicy

from backgammon_ai.agent import Agent
from backgammon_ai.arena.cli import main
from backgammon_ai.arena.games import Series, bot_source, play_series
from backgammon_ai.arena.registry import REGISTRY, AgentBot, PolicyBot, Registry
from backgammon_ai.arena.seats import PolicySeat
from backgammon_ai.policies import RandomPolicy
from backgammon_ai.policy import Policy

TIMING = re.compile(r"\d+ games? in \d+\.\d s: [\d,]+\.\d games per second\.\n")
"""The line the command writes to standard error after a run between bots."""

PLAYS_FIRST = "1\n" * 2_000
"""A person who always types 1: the first legal play, for as long as asked."""


def run_cli(
    *argv: str, typed: str = "", registry: Registry = REGISTRY
) -> tuple[int, str, str]:
    """Run the command with ``argv``; return its status, its output and its errors."""
    stdout, stderr = io.StringIO(), io.StringIO()
    status = main(
        list(argv),
        registry=registry,
        stdin=io.StringIO(typed),
        stdout=stdout,
        stderr=stderr,
    )
    return status, stdout.getvalue(), stderr.getvalue()


def test_a_short_run_reports_the_games_on_standard_output() -> None:
    status, output, errors = run_cli("random", "random", "--games", "10", "--seed", "1")

    assert status == 0
    assert output.startswith("random (1) against random (2): 10 games from seed 1.\n")
    assert "\nPoints per game for random (1): " in output
    assert output.endswith("Points interval: normal approximation over 10 games.\n")
    assert TIMING.fullmatch(errors)


def test_the_same_seed_prints_the_same_report() -> None:
    once = run_cli("random", "random", "--games", "6", "--seed", "42")
    again = run_cli("random", "random", "--games", "6", "--seed", "42")

    assert once[1] == again[1]


def test_without_a_seed_one_is_drawn_and_printed_so_the_run_can_be_repeated() -> None:
    _, output, _ = run_cli("random", "random", "--games", "2")

    found = re.search(r"from seed (\d+)\.", output)
    assert found is not None
    assert run_cli("random", "random", "--games", "2", "--seed", found[1])[1] == output


def test_a_duplicate_run_plays_pairs() -> None:
    status, output, _ = run_cli(
        "random", "random", "--games", "4", "--seed", "1", "--duplicate"
    )

    assert status == 0
    assert "Each pair of games has the same dice, with the sides swapped." in output
    assert output.endswith("Points interval: normal approximation over 2 pairs.\n")


def test_the_help_lists_the_bots_and_the_person() -> None:
    status, output, _ = run_cli("--help")

    assert status == 0
    assert "usage: backgammon-arena" in output
    # The names are padded to the longest one, which grows as bots join.
    assert re.search(r"^  random +Plays a legal play picked at random", output, re.M)
    assert re.search(
        r"^  heuristic +Plays the play a hand-written evaluation", output, re.M
    )
    assert re.search(r"^  pubeval +Plays the play that Tesauro's PubEval", output, re.M)
    assert re.search(r"^  human +You, at this terminal", output, re.M)


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["gnubg", "random"], "invalid choice: 'gnubg'"),
        (["random"], "the following arguments are required: SECOND"),
        (["random", "random", "--games", "0"], "a positive whole number"),
        (["random", "random", "--games", "many"], "a positive whole number"),
        (["random", "random", "--games", "\u00b2"], "a positive whole number"),
        (["random", "random", "--seed", "x"], "invalid int value"),
        (["random", "random", "--games", "3", "--duplicate"], "must be even"),
    ],
    ids=[
        "unknown-bot",
        "one-bot",
        "no-game",
        "not-a-number",
        "superscript-digit",
        "bad-seed",
        "odd-pairs",
    ],
)
def test_a_usage_error_exits_with_status_2_and_says_why(
    argv: list[str], message: str
) -> None:
    status, output, errors = run_cli(*argv)

    assert status == 2
    assert output == ""
    assert message in errors


def test_an_agent_registered_as_a_bot_plays_through_the_command_line() -> None:
    agents: list[InlineAgent] = []

    def build(source: random.Random) -> Agent:
        agents.append(InlineAgent(RandomPolicy(source)))
        return agents[-1]

    registry = REGISTRY.with_bot(
        AgentBot(name="inline", summary="Waits on its loop.", build=build)
    )

    status, output, _ = run_cli(
        "inline", "random", "--games", "3", "--seed", "1", registry=registry
    )

    assert status == 0
    assert output.startswith("inline against random: 3 games from seed 1.")
    assert len(agents) == 1
    assert agents[0].loops
    assert len(set(agents[0].loops)) == 1


def test_a_person_plays_a_whole_game_by_typing_moves() -> None:
    status, output, errors = run_cli(
        "human", "random", "--seed", "3", typed=PLAYS_FIRST
    )

    assert status == 0
    assert "\nGame 1 of 1. White (X): human. Black (O): random.\n" in output
    assert "Opening roll: White " in output
    assert "\nWhite to play " in output
    assert "\nYour play: 1\n" in output
    assert "\n\nhuman against random: 1 game from seed 3." in output
    assert errors == ""


def test_a_person_plays_a_pair_by_default_with_duplicate_dice() -> None:
    _, output, _ = run_cli(
        "random", "human", "--seed", "3", "--duplicate", typed=PLAYS_FIRST
    )

    assert "Game 2 of 2. White (X): human. Black (O): random." in output
    assert "random against human: 2 games from seed 3." in output


@pytest.mark.parametrize("typed", ["q\n", ""], ids=["quit", "end-of-input"])
def test_a_person_who_leaves_before_a_game_ends_gets_no_statistics(
    typed: str,
) -> None:
    status, output, _ = run_cli("human", "random", "--seed", "3", typed=typed)

    assert status == 0
    assert output.endswith(
        "Stopped after 0 complete games of 1.\nNo game was completed.\n"
    )


def first_game_plays(seed: int) -> int:
    """Return how many plays the first bot chooses in game 0 of a run with ``seed``.

    The command line builds its bots from the same sources, so its game 0 is this
    one, play for play.
    """
    counting = CountingPolicy(RandomPolicy(bot_source(seed, 1)))
    second = PolicySeat(RandomPolicy(bot_source(seed, 2)))
    list(play_series(PolicySeat(counting), second, Series(games=1, seed=seed)))
    return counting.plays


def stopping_registry(plays: int) -> Registry:
    """Return a registry with a random bot that is interrupted after ``plays`` plays."""

    def build(source: random.Random) -> Policy:
        return InterruptingPolicy(RandomPolicy(source), plays)

    return REGISTRY.with_bot(
        PolicyBot(name="stopper", summary="Interrupted midway.", build=build)
    )


def test_an_interrupted_run_reports_its_complete_games_and_exits_with_130() -> None:
    registry = stopping_registry(first_game_plays(5))

    status, output, _ = run_cli(
        "stopper", "random", "--seed", "5", "--games", "3", registry=registry
    )

    assert status == 130
    assert "Stopped after 1 complete game of 3.\n" in output
    assert "stopper against random: 1 game from seed 5." in output


def test_an_interrupted_duplicate_run_leaves_the_unfinished_pair_out() -> None:
    registry = stopping_registry(first_game_plays(5))

    status, output, _ = run_cli(
        "stopper",
        "random",
        "--seed",
        "5",
        "--games",
        "4",
        "--duplicate",
        registry=registry,
    )

    assert status == 130
    assert "Stopped after 1 complete game of 4.\n" in output
    assert "The game whose pair was not finished is left out.\n" in output
    assert output.endswith("No game was completed.\n")


def test_the_default_run_between_bots_plays_a_hundred_games() -> None:
    _, output, _ = run_cli(
        "stopper", "random", "--seed", "5", registry=stopping_registry(0)
    )

    assert "Stopped after 0 complete games of 100.\n" in output
