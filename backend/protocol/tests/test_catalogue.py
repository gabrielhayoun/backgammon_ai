"""The catalogue of built-in bots (spec BG-63, U002).

Every body is written by hand, as a client receives it, so the models are checked
against the wire rather than against themselves.
"""

import json
from typing import Final

import pytest
from protocol_frames import changed, without
from pydantic import ValidationError

from backgammon_protocol.catalogue import (
    MAX_BOT_NAME_LENGTH,
    MAX_BOT_SUMMARY_LENGTH,
    BotCatalogue,
    BotRating,
    CatalogueBot,
    PubEvalRecord,
    RatingsRun,
)
from backgammon_protocol.schema import json_schemas
from backgammon_protocol.vocabulary import ErrorCode

VS_PUBEVAL: Final[dict[str, object]] = {
    "games": 1000,
    "points_per_game": 0.512,
    "low": 0.431,
    "high": 0.593,
}
"""A bot's results against PubEval."""

RATING: Final[dict[str, object]] = {
    "fibs_rating": 2067.81,
    "matches_played": 500,
    "matches_won": 412,
    "vs_pubeval": VS_PUBEVAL,
}
"""A rated bot's entry in the report."""

RUN: Final[dict[str, object]] = {
    "as_of": "2026-12-25",
    "match_length": 5,
    "matches": 1500,
    "matches_per_pair": 100,
    "cube": True,
}
"""The run behind the ratings."""

RATED: Final[dict[str, object]] = {
    "id": "bot-td-1ply",
    "display_name": "TD 1-ply",
    "summary": "The TD-Gammon network, looking one roll ahead.",
    "rung": 6,
    "available": True,
    "rating": RATING,
    "difficulties": [],
    "default_difficulty": None,
    "commentary": "analysis",
}
UNRATED: Final[dict[str, object]] = {
    "id": "bot-random",
    "display_name": "Random",
    "summary": "Plays a random legal play.",
    "rung": 1,
    "available": True,
    "rating": None,
    "difficulties": [],
    "default_difficulty": None,
    "commentary": "none",
}
WITH_LEVELS: Final[dict[str, object]] = {
    "id": "bot-claude-opus-5-5",
    "display_name": "Claude Opus 5.5",
    "summary": "Claude chooses each play and says why in one line.",
    "rung": 10,
    "available": True,
    "rating": None,
    "difficulties": ["easy", "medium", "hard"],
    "default_difficulty": "medium",
    "commentary": "comment",
}
"""A bot with levels, such as a Claude bot (spec BG-65)."""


@pytest.mark.parametrize(
    "body", [RATED, UNRATED, WITH_LEVELS], ids=["rated", "unrated", "with-levels"]
)
def test_a_catalogue_bot_reads_and_writes_the_same_json(
    body: dict[str, object],
) -> None:
    bot = CatalogueBot.model_validate_json(json.dumps(body))

    assert json.loads(bot.model_dump_json()) == body


@pytest.mark.parametrize(
    "body",
    [
        changed(WITH_LEVELS, "difficulties", ["brutal"]),
        changed(WITH_LEVELS, "default_difficulty", "Hard"),
        without(UNRATED, "difficulties"),
        without(UNRATED, "default_difficulty"),
    ],
    ids=["unknown-level", "unknown-default", "no-levels-key", "no-default-key"],
)
def test_a_difficulty_is_easy_medium_or_hard(body: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        CatalogueBot.model_validate_json(json.dumps(body))


@pytest.mark.parametrize(
    "body",
    [
        changed(UNRATED, "commentary", "notice"),
        changed(UNRATED, "commentary", "comments"),
        changed(UNRATED, "commentary", None),
        without(UNRATED, "commentary"),
    ],
    ids=["a-line-kind-is-not-a-way-of-talking", "unknown", "null", "no-key"],
)
def test_a_bot_comments_analyses_or_says_nothing(body: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        CatalogueBot.model_validate_json(json.dumps(body))


@pytest.mark.parametrize("way", ["none", "comment", "analysis"])
def test_every_way_of_talking_is_accepted(way: str) -> None:
    bot = CatalogueBot.model_validate_json(
        json.dumps(changed(UNRATED, "commentary", way))
    )

    assert bot.commentary == way


def test_a_catalogue_holds_its_bots_in_order_and_the_run_behind_their_ratings() -> None:
    body = {"bots": [UNRATED, RATED], "ratings_run": RUN}

    catalogue = BotCatalogue.model_validate_json(json.dumps(body))

    assert [bot.rung for bot in catalogue.bots] == [1, 6]
    assert json.loads(catalogue.model_dump_json()) == body


def test_a_catalogue_without_a_report_has_no_run() -> None:
    body = {"bots": [UNRATED], "ratings_run": None}

    catalogue = BotCatalogue.model_validate_json(json.dumps(body))

    assert catalogue.ratings_run is None
    assert json.loads(catalogue.model_dump_json()) == body


def test_an_empty_catalogue_is_valid() -> None:
    catalogue = BotCatalogue.model_validate_json('{"bots": [], "ratings_run": null}')

    assert catalogue.bots == ()


@pytest.mark.parametrize(
    "body",
    [{"bots": []}, {"ratings_run": None}, {"bots": [], "ratings_run": None, "x": 1}],
    ids=["no-run", "no-bots", "extra-field"],
)
def test_an_incomplete_catalogue_is_refused(body: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        BotCatalogue.model_validate_json(json.dumps(body))


@pytest.mark.parametrize(
    "body",
    [
        changed(RATING, "matches_played", -1),
        changed(RATING, "matches_won", 501),
        changed(RATING, "matches_won", -1),
        changed(RATING, "fibs_rating", "2067"),
        without(RATING, "vs_pubeval"),
        {**RATING, "extra": 1},
    ],
    ids=[
        "negative-matches",
        "more-wins-than-matches",
        "negative-wins",
        "rating-as-text",
        "no-pubeval-field",
        "extra-field",
    ],
)
def test_an_inconsistent_or_incomplete_rating_is_refused(
    body: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        BotRating.model_validate_json(json.dumps(body))


def test_the_yardstick_has_a_rating_and_no_results_against_itself() -> None:
    body = changed(RATING, "vs_pubeval", None)

    rating = BotRating.model_validate_json(json.dumps(body))

    assert rating.vs_pubeval is None


@pytest.mark.parametrize(
    "body",
    [
        changed(VS_PUBEVAL, "low", 0.6),
        changed(VS_PUBEVAL, "high", 0.4),
        changed(VS_PUBEVAL, "games", 0),
        without(VS_PUBEVAL, "high"),
    ],
    ids=[
        "interval-above-the-estimate",
        "interval-below-the-estimate",
        "no-games",
        "no-high",
    ],
)
def test_inconsistent_results_against_pubeval_are_refused(
    body: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        PubEvalRecord.model_validate_json(json.dumps(body))


@pytest.mark.parametrize(
    "body",
    [
        changed(RUN, "as_of", "yesterday"),
        changed(RUN, "match_length", 0),
        changed(RUN, "matches", 0),
        changed(RUN, "matches_per_pair", 0),
        changed(RUN, "cube", "yes"),
        without(RUN, "cube"),
    ],
    ids=["bad-date", "no-length", "no-matches", "no-pairs", "cube-as-text", "no-cube"],
)
def test_an_invalid_run_is_refused(body: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        RatingsRun.model_validate_json(json.dumps(body))


def test_a_run_reads_and_writes_the_same_json() -> None:
    run = RatingsRun.model_validate_json(json.dumps(RUN))

    assert json.loads(run.model_dump_json()) == RUN


@pytest.mark.parametrize(
    "body",
    [
        changed(RATED, "id", "not an id!"),
        changed(RATED, "display_name", ""),
        changed(RATED, "display_name", "n" * (MAX_BOT_NAME_LENGTH + 1)),
        changed(RATED, "summary", ""),
        changed(RATED, "summary", "s" * (MAX_BOT_SUMMARY_LENGTH + 1)),
        changed(RATED, "rung", 0),
        changed(RATED, "available", "yes"),
        without(RATED, "rating"),
        without(RATED, "available"),
    ],
    ids=[
        "bad-id",
        "empty-name",
        "long-name",
        "empty-summary",
        "long-summary",
        "rung-zero",
        "availability-as-text",
        "rating-left-out",
        "availability-left-out",
    ],
)
def test_an_invalid_catalogue_bot_is_refused(body: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        CatalogueBot.model_validate_json(json.dumps(body))


def test_the_catalogue_is_a_root_of_the_contract() -> None:
    schemas = json_schemas()

    assert {
        "BotCatalogue",
        "CatalogueBot",
        "BotRating",
        "PubEvalRecord",
        "RatingsRun",
    } <= set(schemas)


def test_an_unavailable_bot_has_its_own_error_code() -> None:
    assert "BOT_UNAVAILABLE" in ErrorCode.__value__.__args__
