"""The ratings report: appending runs, the JSON it writes, and its strict reader."""

import copy
import json
from collections.abc import Callable

import pytest

from backgammon_ai.ratings import (
    FORMAT,
    VERSION,
    InvalidRatingsError,
    MatchResult,
    PubEvalResult,
    RatingsReport,
    RunAlreadyRatedError,
    RunInfo,
    Span,
    add_run,
    rate_matches,
    read_report,
    report_json,
)

DIGEST = "ab" * 32
"""A SHA-256 digest, in hexadecimal."""

PUBEVAL = PubEvalResult(
    games=2_000,
    wins=1_250,
    seed=7,
    points_per_game=0.387,
    interval=Span(low=0.361, high=0.412),
)


def run_info(
    *,
    digest: str = DIGEST,
    date: str = "2026-12-25",
    bots: tuple[str, ...] = ("a", "b", "c"),
) -> RunInfo:
    """Return a run of the given bots."""
    return RunInfo(
        date=date,
        seed=1,
        length=5,
        crawford=True,
        max_cube=64,
        duplicate=True,
        matches_per_pair=60,
        matches=4,
        games=17,
        log_sha256=digest,
        bots=bots,
    )


RESULTS = [
    MatchResult(winner="a", loser="b", length=5, games=4),
    MatchResult(winner="a", loser="c", length=5, games=5),
    MatchResult(winner="b", loser="c", length=5, games=3),
    MatchResult(winner="c", loser="a", length=5, games=5),
]
"""Four matches of three bots."""


def first_report() -> RatingsReport:
    """Return the report of a first run, with PubEval measured for ``a`` only."""
    return add_run(None, run_info(), rate_matches(RESULTS), {"a": PUBEVAL})


def test_a_first_run_ranks_the_bots_and_starts_their_history() -> None:
    report = first_report()

    assert [bot.name for bot in report.bots] == ["a", "b", "c"]
    ratings = [bot.rating for bot in report.bots]
    assert ratings == sorted(ratings, reverse=True)
    a = report.bot("a")
    assert a is not None
    assert (a.matches, a.wins, a.games, a.experience) == (3, 2, 14, 15)
    assert a.pubeval == PUBEVAL
    assert len(a.history) == 1
    entry = a.history[0]
    assert (entry.date, entry.seed, entry.matches, entry.wins) == (
        "2026-12-25",
        1,
        3,
        2,
    )
    assert entry.before == 1500.0
    assert entry.change == pytest.approx(a.rating - 1500.0, abs=0.006)
    assert report.bot("nobody") is None
    assert report.runs == (run_info(),)


def test_ratings_are_kept_to_two_decimals() -> None:
    for bot in first_report().bots:
        assert bot.rating == round(bot.rating, 2)
        assert bot.history[-1].after == bot.rating


def test_a_second_run_continues_and_appends_to_the_history() -> None:
    before = first_report()
    second = [MatchResult(winner="b", loser="a", length=5, games=2)]

    outcome = rate_matches(second, before.ratings)
    after = add_run(
        before,
        run_info(digest="cd" * 32, date="2027-01-02", bots=("a", "b")),
        outcome,
        {},
    )

    assert len(after.runs) == 2
    a, b, c = (after.bot(name) for name in "abc")
    assert a is not None
    assert b is not None
    assert c is not None
    assert [entry.date for entry in a.history] == ["2026-12-25", "2027-01-02"]
    assert a.history[1].before == a.history[0].after
    assert (a.history[1].matches, a.history[1].wins) == (1, 0)
    assert (a.matches, b.matches) == (4, 3)
    assert a.pubeval == PUBEVAL
    old_c = before.bot("c")
    assert old_c is not None
    assert c == old_c
    assert len(c.history) == 1


def test_a_run_that_measured_pubeval_again_replaces_the_old_measure() -> None:
    before = first_report()
    again = PubEvalResult(
        games=4, wins=3, seed=9, points_per_game=0.5, interval=Span(low=-1.0, high=2.0)
    )

    after = add_run(
        before,
        run_info(digest="cd" * 32),
        rate_matches([], before.ratings),
        {"a": again},
    )

    a = after.bot("a")
    assert a is not None
    assert a.pubeval == again


def test_a_match_log_is_rated_once() -> None:
    before = first_report()

    with pytest.raises(RunAlreadyRatedError, match="already rated"):
        add_run(before, run_info(), rate_matches(RESULTS, before.ratings), {})


def test_the_json_is_the_same_bytes_for_the_same_report_and_reads_back() -> None:
    report = first_report()

    text = report_json(report)

    assert text == report_json(first_report())
    assert text.endswith("}\n")
    document = json.loads(text)
    assert document["format"] == FORMAT
    assert document["version"] == VERSION
    assert document["start_rating"] == 1500.0
    assert (document["ramp_start"], document["ramp_points"]) == (5.0, 400)
    assert read_report(text) == report
    assert report_json(read_report(text)) == text


def good() -> dict[str, object]:
    """Return the document of a valid report with two runs, as plain data."""
    before = first_report()
    outcome = rate_matches(
        [MatchResult(winner="b", loser="a", length=5, games=2)], before.ratings
    )
    after = add_run(
        before, run_info(digest="cd" * 32, bots=("a", "b")), outcome, {"b": PUBEVAL}
    )
    return json.loads(report_json(after))  # type: ignore[no-any-return]


def bot(document: dict[str, object], index: int = 0) -> dict[str, object]:
    """Return the ``index``-th bot of a document."""
    return document["bots"][index]  # type: ignore[index, no-any-return]


def edit(change: Callable[[dict[str, object]], None]) -> str:
    """Return a valid document, changed by ``change``, as text."""
    document = copy.deepcopy(good())
    change(document)
    return json.dumps(document)


def set_bot(index: int, key: str, value: object) -> Callable[[dict[str, object]], None]:
    """Return a change that sets ``key`` of the ``index``-th bot."""

    def change(document: dict[str, object]) -> None:
        bot(document, index)[key] = value

    return change


def set_run(key: str, value: object) -> Callable[[dict[str, object]], None]:
    """Return a change that sets ``key`` of the first run."""

    def change(document: dict[str, object]) -> None:
        document["runs"][0][key] = value  # type: ignore[index]

    return change


def set_entry(key: str, value: object) -> Callable[[dict[str, object]], None]:
    """Return a change that sets ``key`` of the first bot's first history entry."""

    def change(document: dict[str, object]) -> None:
        bot(document)["history"][0][key] = value  # type: ignore[index]

    return change


def set_pubeval(key: str, value: object) -> Callable[[dict[str, object]], None]:
    """Return a change that sets ``key`` of the first bot's PubEval results."""

    def change(document: dict[str, object]) -> None:
        bot(document)["pubeval"][key] = value  # type: ignore[index]

    return change


def top(key: str, value: object) -> Callable[[dict[str, object]], None]:
    """Return a change that sets ``key`` of the document."""

    def change(document: dict[str, object]) -> None:
        document[key] = value

    return change


def drop(
    path: Callable[[dict[str, object]], dict[str, object]], key: str
) -> Callable[[dict[str, object]], None]:
    """Return a change that removes ``key`` of the object ``path`` finds."""

    def change(document: dict[str, object]) -> None:
        del path(document)[key]

    return change


def swap_bots(document: dict[str, object]) -> None:
    """Put the bots out of order."""
    document["bots"].reverse()  # type: ignore[attr-defined]


def repeat_bot(document: dict[str, object]) -> None:
    """List the first bot twice."""
    document["bots"].append(copy.deepcopy(bot(document)))  # type: ignore[attr-defined]


def not_an_object(document: dict[str, object]) -> None:
    """Make the first bot a list."""
    document["bots"][0] = []  # type: ignore[index]


CASES = [
    ("a document that is not an object", lambda: "[]", "the document is not an object"),
    ("a missing field", lambda: edit(drop(lambda d: d, "runs")), "lacks"),
    ("an unknown field", lambda: edit(top("extra", 1)), "unknown"),
    ("another format", lambda: edit(top("format", "elo")), "format"),
    ("another version", lambda: edit(top("version", 2)), "version"),
    ("another start", lambda: edit(top("start_rating", 1000.0)), "start_rating"),
    ("another ramp start", lambda: edit(top("ramp_start", 3.0)), "ramp_start"),
    ("another ramp length", lambda: edit(top("ramp_points", 100)), "ramp_points"),
    ("runs that are not a list", lambda: edit(top("runs", {})), "not a list"),
    ("a bot that is not an object", lambda: edit(not_an_object), "not an object"),
    ("a digest that is short", lambda: edit(set_run("log_sha256", "ab")), "SHA-256"),
    (
        "a digest that is not hex",
        lambda: edit(set_run("log_sha256", "xy" * 32)),
        "SHA-256",
    ),
    (
        "a run's bots that are not a list",
        lambda: edit(set_run("bots", "ab")),
        "not a list",
    ),
    ("a run's bot without a name", lambda: edit(set_run("bots", [""])), "not a text"),
    ("a seed that is a boolean", lambda: edit(set_run("seed", True)), "whole number"),
    ("a seed that is a float", lambda: edit(set_run("seed", 1.5)), "whole number"),
    ("a length of zero", lambda: edit(set_run("length", 0)), "below 1"),
    ("a flag that is a number", lambda: edit(set_run("crawford", 1)), "true or false"),
    (
        "a date that is not one",
        lambda: edit(set_run("date", "yesterday")),
        "not a date",
    ),
    (
        "a date not written in full",
        lambda: edit(set_run("date", "20261225")),
        "YYYY-MM-DD",
    ),
    ("a date that is a number", lambda: edit(set_run("date", 5)), "not a text"),
    (
        "a rating that is text",
        lambda: edit(set_bot(0, "rating", "high")),
        "finite number",
    ),
    (
        "a rating that is a boolean",
        lambda: edit(set_bot(0, "rating", True)),
        "finite number",
    ),
    (
        "a rating that is not finite",
        lambda: edit(set_bot(0, "rating", float("nan"))),
        "finite number",
    ),
    ("a negative count", lambda: edit(set_bot(0, "games", -1)), "below 0"),
    ("a bot without a name", lambda: edit(set_bot(0, "name", "")), "not a text"),
    ("more wins than matches", lambda: edit(set_bot(0, "wins", 99)), "more wins"),
    (
        "a history that does not add up in matches",
        lambda: edit(set_bot(0, "matches", 99)),
        "matches",
    ),
    (
        "a history that does not add up in wins",
        lambda: edit(set_entry("wins", 0)),
        "wins",
    ),
    (
        "a history that ends elsewhere",
        lambda: edit(set_bot(0, "rating", 1.0)),
        "last history",
    ),
    (
        "a change that is not the difference",
        lambda: edit(set_entry("change", 99.0)),
        "change",
    ),
    (
        "a history that is not a list",
        lambda: edit(set_bot(0, "history", 1)),
        "not a list",
    ),
    (
        "a PubEval interval that ends first",
        lambda: edit(set_pubeval("low", 9.0)),
        "interval",
    ),
    (
        "more PubEval wins than games",
        lambda: edit(set_pubeval("wins", 5_000)),
        "PubEval wins",
    ),
    (
        "PubEval results that are not an object",
        lambda: edit(set_bot(0, "pubeval", 3)),
        "not an object",
    ),
    ("a bot listed twice", lambda: edit(repeat_bot), "more than once"),
    ("bots out of order", lambda: edit(swap_bots), "best rated first"),
]


@pytest.mark.parametrize(
    ("text", "message"),
    [pytest.param(make, message, id=name) for name, make, message in CASES],
)
def test_the_reader_refuses_what_the_format_does_not_say(
    text: Callable[[], str], message: str
) -> None:
    with pytest.raises(InvalidRatingsError, match=message):
        read_report(text())


def test_the_reader_refuses_text_that_is_not_json() -> None:
    with pytest.raises(InvalidRatingsError, match="not JSON"):
        read_report("{")


def test_a_bot_without_pubeval_results_reads_back_as_none() -> None:
    document = good()
    assert bot(document, 2)["pubeval"] is None

    read = read_report(json.dumps(document))

    assert read.bots[2].pubeval is None
