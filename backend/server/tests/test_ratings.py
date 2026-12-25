"""The ratings report, read for the catalogue (spec BG-63, Q005, U004).

The committed report of BG-59 is the real thing to read; the failure cases are that
report with one thing wrong. What these tests pin is that nothing in a report, however
wrong, can stop the server or reach a client in a broken shape.
"""

import json
import logging
from datetime import date
from pathlib import Path
from typing import Final

import pytest

from backgammon_ai.ratings import read_report
from backgammon_ai.td import CHAMPION_FOLDER
from backgammon_server.application.catalogue import PubEvalRecord, RatingsRun
from backgammon_server.infrastructure.ratings import (
    RATINGS_FILE,
    Ratings,
    read_ratings,
)

LOGGER: Final = "backgammon_server.infrastructure.ratings"


def document() -> dict[str, object]:
    """The committed report, as JSON, to change one thing in."""
    loaded: dict[str, object] = json.loads(RATINGS_FILE.read_text(encoding="utf-8"))
    return loaded


def written(tmp_path: Path, content: object) -> Path:
    """Write ``content`` as a report file and return its path."""
    path = tmp_path / "ratings.json"
    path.write_text(
        content if isinstance(content, str) else json.dumps(content), encoding="utf-8"
    )
    return path


def bot_entry(report: dict[str, object], name: str) -> dict[str, object]:
    """The entry of the bot called ``name`` in a report's JSON."""
    bots = report["bots"]
    assert isinstance(bots, list)
    (found,) = [bot for bot in bots if bot["name"] == name]
    assert isinstance(found, dict)
    return found


def test_the_report_is_committed_beside_the_champion() -> None:
    assert CHAMPION_FOLDER.parent / "ratings.json" == RATINGS_FILE
    assert RATINGS_FILE.is_file()


def test_the_committed_report_gives_each_bot_its_rating_and_the_last_run() -> None:
    reported = read_report(RATINGS_FILE.read_text(encoding="utf-8"))

    ratings = read_ratings()

    assert set(ratings.bots) == {bot.name for bot in reported.bots}
    for bot in reported.bots:
        rating = ratings.bots[bot.name]
        assert (rating.fibs_rating, rating.matches_played, rating.matches_won) == (
            bot.rating,
            bot.matches,
            bot.wins,
        )
        if bot.pubeval is None:
            assert rating.vs_pubeval is None
        else:
            assert rating.vs_pubeval == PubEvalRecord(
                games=bot.pubeval.games,
                points_per_game=bot.pubeval.points_per_game,
                low=bot.pubeval.interval.low,
                high=bot.pubeval.interval.high,
            )
    last = reported.runs[-1]
    assert ratings.run == RatingsRun(
        as_of=date.fromisoformat(last.date),
        match_length=last.length,
        matches=last.matches,
        matches_per_pair=last.matches_per_pair,
        cube=last.max_cube > 1,
    )


def test_pubeval_is_the_yardstick_and_has_no_results_against_itself() -> None:
    assert read_ratings().bots["pubeval"].vs_pubeval is None


def test_a_missing_report_leaves_the_ratings_out_and_is_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        ratings = read_ratings(tmp_path / "absent.json")

    assert ratings == Ratings()
    assert "absent.json cannot be read" in caplog.text


def damaged(change: str) -> object:
    """The committed report with one thing wrong, by the name of the damage."""
    report = document()
    if change == "version":
        report["version"] = 2
    elif change == "format":
        report["format"] = "something-else"
    elif change == "start":
        report["start_rating"] = 1000.0
    elif change == "bots-out-of-order":
        bots = report["bots"]
        assert isinstance(bots, list)
        report["bots"] = bots[::-1]
    elif change == "history":
        bot_entry(report, "td-1ply")["matches"] = 501
    elif change == "text":
        return "not json"
    elif change == "unknown-field":
        report["extra"] = 1
    return report


@pytest.mark.parametrize(
    "change",
    [
        "version",
        "format",
        "start",
        "bots-out-of-order",
        "history",
        "text",
        "unknown-field",
    ],
)
def test_a_report_that_is_not_valid_leaves_every_rating_out_and_is_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, change: str
) -> None:
    path = written(tmp_path, damaged(change))

    with caplog.at_level(logging.WARNING, logger=LOGGER):
        ratings = read_ratings(path)

    assert ratings == Ratings()
    assert "is not a valid report" in caplog.text


def test_a_report_with_no_run_leaves_the_ratings_out_and_is_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    report = document()
    report["runs"] = []
    report["bots"] = []

    with caplog.at_level(logging.WARNING, logger=LOGGER):
        ratings = read_ratings(written(tmp_path, report))

    assert ratings == Ratings()
    assert "holds no run" in caplog.text


def test_results_against_pubeval_whose_interval_misses_their_estimate_are_left_out(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    report = document()
    versus = bot_entry(report, "td-1ply")["pubeval"]
    assert isinstance(versus, dict)
    versus["points_per_game"] = versus["high"] + 1

    with caplog.at_level(logging.WARNING, logger=LOGGER):
        ratings = read_ratings(written(tmp_path, report))

    assert ratings.bots["td-1ply"].vs_pubeval is None
    assert (
        ratings.bots["td-1ply"].fibs_rating
        == read_ratings().bots["td-1ply"].fibs_rating
    )
    assert ratings.bots["td-0ply"].vs_pubeval is not None
    assert "gives td-1ply an interval" in caplog.text
