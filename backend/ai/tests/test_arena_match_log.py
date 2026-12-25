"""The reader of a round-robin's JSON log: strict, and read in the log's own order."""

import copy
import json
from collections.abc import Callable

import pytest
from ai_test_ratings import small_log

from backgammon_ai.arena.match_log import (
    InvalidMatchLogError,
    LoggedMatch,
    rated_results,
    read_match_log,
)
from backgammon_ai.arena.match_report import JSON_VERSION
from backgammon_ai.ratings import MatchResult


def document() -> dict[str, object]:
    """Return a small log as plain data."""
    return json.loads(small_log())  # type: ignore[no-any-return]


def edit(change: Callable[[dict[str, object]], None]) -> str:
    """Return a small log, changed by ``change``, as text."""
    data = copy.deepcopy(document())
    change(data)
    return json.dumps(data)


def set_top(key: str, value: object) -> Callable[[dict[str, object]], None]:
    """Return a change that sets ``key`` of the header."""

    def change(data: dict[str, object]) -> None:
        data[key] = value

    return change


def set_match(key: str, value: object) -> Callable[[dict[str, object]], None]:
    """Return a change that sets ``key`` of the first match."""

    def change(data: dict[str, object]) -> None:
        data["matches"][0][key] = value  # type: ignore[index]

    return change


def set_pair(key: str, value: object) -> Callable[[dict[str, object]], None]:
    """Return a change that sets ``key`` of the first pair."""

    def change(data: dict[str, object]) -> None:
        data["pairs"][0][key] = value  # type: ignore[index]

    return change


def drop_top(key: str) -> Callable[[dict[str, object]], None]:
    """Return a change that removes ``key`` of the header."""

    def change(data: dict[str, object]) -> None:
        del data[key]

    return change


def duplicate_order(data: dict[str, object]) -> None:
    """Give the second match the first one's place in the schedule."""
    data["matches"][1]["order"] = 0  # type: ignore[index]


def foreign_winner(data: dict[str, object]) -> None:
    """Name as the winner a bot that did not play the first match."""
    match = data["matches"][0]  # type: ignore[index]
    bots: list[str] = data["bots"]  # type: ignore[assignment]
    others = [name for name in bots if name not in (match["first"], match["second"])]
    match["winner"] = others[0]


def play_itself(data: dict[str, object]) -> None:
    """Make the first match one of a bot against itself."""
    match = data["matches"][0]  # type: ignore[index]
    match["second"] = match["first"]


CASES = [
    ("text that is not JSON", lambda: "{", "not JSON"),
    ("a log that is not an object", lambda: "[]", "the log is not an object"),
    ("another version", lambda: edit(set_top("version", JSON_VERSION + 1)), "version"),
    ("a missing field", lambda: edit(drop_top("seed")), "lacks"),
    ("an unknown field", lambda: edit(set_top("extra", 1)), "unknown"),
    ("money games", lambda: edit(set_top("length", None)), "money games"),
    ("a length of zero", lambda: edit(set_top("length", 0)), "below 1"),
    ("a seed that is text", lambda: edit(set_top("seed", "one")), "whole number"),
    ("a boolean for a number", lambda: edit(set_top("max_cube", True)), "whole number"),
    ("a flag that is a number", lambda: edit(set_top("duplicate", 1)), "true or false"),
    ("bots that are not a list", lambda: edit(set_top("bots", "ab")), "not a list"),
    ("a bot that is no text", lambda: edit(set_top("bots", [1, 2])), "not a text"),
    ("a bot without a name", lambda: edit(set_pair("first", "")), "not a text"),
    ("a pair of an unknown bot", lambda: edit(set_pair("first", "ghost")), "ghost"),
    ("a match of an unknown bot", lambda: edit(set_match("second", "ghost")), "ghost"),
    ("a winner who did not play", lambda: edit(foreign_winner), "winner"),
    ("a bot against itself", lambda: edit(play_itself), "winner"),
    ("a negative score", lambda: edit(set_match("first_score", -1)), "below 0"),
    ("a match of no game", lambda: edit(set_match("games", 0)), "below 1"),
    (
        "a match that is not an object",
        lambda: edit(set_top("matches", [1])),
        "not an object",
    ),
    ("no match", lambda: edit(set_top("matches", [])), "no match"),
    ("a gap in the order", lambda: edit(set_match("order", 99)), "without a gap"),
    ("a repeat in the order", lambda: edit(duplicate_order), "without a gap"),
]


@pytest.mark.parametrize(
    ("text", "message"),
    [pytest.param(make, message, id=name) for name, make, message in CASES],
)
def test_the_reader_refuses_what_the_writer_cannot_have_written(
    text: Callable[[], str], message: str
) -> None:
    with pytest.raises(InvalidMatchLogError, match=message):
        read_match_log(text())


def test_a_log_reads_back_as_it_was_played() -> None:
    log = read_match_log(small_log(seed=3, matches=4, length=3))

    assert log.seed == 3
    assert (log.length, log.crawford, log.jacoby, log.max_cube) == (3, True, False, 64)
    assert (log.duplicate, log.matches_per_pair) == (True, 4)
    assert log.bots == ("random", "heuristic", "pubeval")
    assert [(pair.first, pair.second) for pair in log.pairs] == [
        ("random", "heuristic"),
        ("random", "pubeval"),
        ("heuristic", "pubeval"),
    ]
    assert len(log.matches) == 12
    assert [match.order for match in log.matches] == list(range(12))
    assert log.games == sum(match.games for match in log.matches)
    for match in log.matches:
        assert match.winner in (match.first, match.second)
        assert match.loser in (match.first, match.second)
        assert match.loser != match.winner
        assert (match.first_score >= 3) == (match.winner == match.first)


def test_the_matches_are_read_in_their_own_order_whatever_the_lines_are() -> None:
    data = document()
    shuffled = copy.deepcopy(data)
    shuffled["matches"].reverse()  # type: ignore[attr-defined]

    assert read_match_log(json.dumps(shuffled)) == read_match_log(json.dumps(data))


def test_the_results_to_rate_follow_the_order_and_carry_the_length() -> None:
    log = read_match_log(small_log(length=3))

    results = rated_results(log)

    assert len(results) == len(log.matches)
    assert results[0] == MatchResult(
        winner=log.matches[0].winner,
        loser=log.matches[0].loser,
        length=3,
        games=log.matches[0].games,
    )
    assert all(result.length == 3 for result in results)


def test_a_match_names_its_loser() -> None:
    match = LoggedMatch(
        order=0,
        first="a",
        second="b",
        index=0,
        white="a",
        winner="b",
        first_score=1,
        second_score=3,
        games=2,
    )

    assert match.loser == "a"


def test_a_log_cut_short_can_list_a_bot_that_has_not_played() -> None:
    data = json.loads(small_log())
    kept: list[dict[str, object]] = [
        match
        for match in data["matches"]
        if "pubeval" not in (match["first"], match["second"])
    ]
    for order, match in enumerate(kept):
        match["order"] = order
    data["matches"] = kept

    log = read_match_log(json.dumps(data))

    assert log.bots == ("random", "heuristic", "pubeval")
    assert log.players == ("random", "heuristic")
