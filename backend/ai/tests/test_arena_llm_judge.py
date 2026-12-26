"""The judge: replaying recorded decisions and valuing every legal play (BG-83)."""

import copy
import gzip
import json
from collections.abc import Sequence
from pathlib import Path

import pytest
from ai_test_tournament import (
    Line,
    call,
    heuristic_policy,
    judge_policy,
    play_lines,
    random_policy,
)

from backgammon_ai.arena.errors import ArenaError
from backgammon_ai.arena.games import ARENA_SETTINGS
from backgammon_ai.arena.llm_judge import (
    CACHE_FORMAT,
    Judge,
    Judgement,
    JudgementCache,
    Valuation,
    judge_session,
)
from backgammon_ai.arena.recording import InvalidRecordError
from backgammon_ai.evaluators import HeuristicEvaluator
from backgammon_ai.search import Position

NAMES = ("judge-bot", "random-bot")


class CountingEvaluator:
    """The heuristic evaluator, counting how many positions it was asked about."""

    def __init__(self) -> None:
        """Start with no position valued."""
        self.valued = 0
        self.inner = HeuristicEvaluator()

    def evaluate(self, positions: Sequence[Position]) -> Sequence[float]:
        """Value the positions, and count them."""
        self.valued += len(positions)
        return self.inner.evaluate(positions)


def judged(
    lines: Sequence[Line],
    judge: Judge | None = None,
    cache: JudgementCache | None = None,
) -> list[Judgement]:
    """Judge a game of ``judge-bot`` (White) against ``random-bot``."""
    return list(
        judge_session(
            "g#0",
            ARENA_SETTINGS,
            lines,
            judge or Judge(HeuristicEvaluator(), name="heuristic", plies=0),
            white=NAMES[0],
            black=NAMES[1],
            cache=cache,
        )
    )


@pytest.fixture(scope="module")
def game() -> list[Line]:
    """A game of the judge's own choices against a random bot."""
    return play_lines(judge_policy(), random_policy(3), names=NAMES, seed=3)


def test_a_bot_that_plays_the_judges_choice_gives_away_nothing(
    game: list[Line],
) -> None:
    mine = [j for j in judged(game) if j.bot == NAMES[0]]

    assert mine
    assert all(j.is_best for j in mine)
    assert all(j.loss == 0 for j in mine)


def test_a_random_bot_gives_equity_away_and_the_judge_names_the_better_play(
    game: list[Line],
) -> None:
    theirs = [j for j in judged(game) if j.bot == NAMES[1]]

    losing = [j for j in theirs if j.loss > 0]
    assert losing
    for judgement in losing:
        assert not judgement.is_best
        assert judgement.valuation.best != judgement.chosen
        assert judgement.valuation.equity > judgement.valuation.equity - judgement.loss
    assert all(j.loss >= 0 for j in theirs)


def test_only_decisions_with_a_choice_are_judged(game: list[Line]) -> None:
    judgements = judged(game)

    unforced = [
        line
        for line in game
        if line["type"] == "step" and line["kind"] == "play" and not line["forced"]
    ]
    assert len(judgements) == len(unforced)
    assert [j.step for j in judgements] == [line["n"] for line in unforced]
    assert all(j.valuation.plays > 1 for j in judgements)
    assert all(j.game == "g#0" for j in judgements)


def test_a_decision_says_which_side_it_was_by_the_bot(game: list[Line]) -> None:
    judgements = judged(game)
    sides = {
        line["n"]: line["side"]
        for line in game
        if line["type"] == "step" and line["kind"] == "play" and not line["forced"]
    }

    for judgement in judgements:
        expected = NAMES[0] if sides[judgement.step] == "white" else NAMES[1]
        assert judgement.bot == expected


def test_the_calls_of_a_step_say_who_played_and_with_what_comment() -> None:
    lines = play_lines(
        heuristic_policy(),
        heuristic_policy(),
        names=NAMES,
        calls_for={
            NAMES[0]: call(model="claude-haiku-5-5", comment="Building the bar."),
            NAMES[1]: call(fallback="timeout"),
        },
    )

    judgements = judged(lines)

    mine = [j for j in judgements if j.bot == NAMES[0]]
    theirs = [j for j in judgements if j.bot == NAMES[1]]
    assert mine
    assert all(not j.fallback and j.comment == "Building the bar." for j in mine)
    assert all(j.model == "claude-haiku-5-5" for j in mine)
    assert theirs
    assert all(j.fallback and j.comment is None for j in theirs)


def test_a_decision_without_calls_has_no_model_and_no_comment(game: list[Line]) -> None:
    judgement = judged(game)[0]

    assert (judgement.fallback, judgement.model, judgement.comment) == (
        False,
        None,
        None,
    )


def test_a_deeper_judge_values_the_same_plays_at_its_own_depth(
    game: list[Line],
) -> None:
    shallow = judged(game[:30], Judge(HeuristicEvaluator(), plies=0))
    deep = judged(game[:30], Judge(HeuristicEvaluator(), plies=1))

    assert [j.step for j in shallow] == [j.step for j in deep]
    assert [j.valuation.equity for j in shallow] != [j.valuation.equity for j in deep]


def test_valuations_kept_in_a_cache_are_not_searched_again(game: list[Line]) -> None:
    evaluator = CountingEvaluator()
    judge = Judge(evaluator, name="counting", plies=0)
    cache = JudgementCache("counting", 0)
    first = judged(game, judge, cache)
    searched = evaluator.valued

    again = judged(game, judge, cache)

    assert evaluator.valued == searched
    assert again == first
    assert len(cache) == len(first)
    assert cache.found == len(first)


def test_a_cache_survives_a_file_and_is_ignored_by_another_judge(
    game: list[Line], tmp_path: Path
) -> None:
    cache = JudgementCache("heuristic", 0)
    first = judged(game, cache=cache)
    path = tmp_path / "nested" / "judgements.jsonl.gz"

    cache.save(path)
    same = JudgementCache.load(path, "heuristic", 0)
    other_judge = JudgementCache.load(path, "td-champion", 0)
    other_depth = JudgementCache.load(path, "heuristic", 1)

    assert len(same) == len(first)
    assert judged(game, cache=same) == [
        Judgement(
            game=j.game,
            step=j.step,
            bot=j.bot,
            chosen=j.chosen,
            valuation=Valuation(
                plays=j.valuation.plays,
                loss=round(j.valuation.loss, 6),
                best=j.valuation.best,
                equity=round(j.valuation.equity, 6),
            ),
            fallback=j.fallback,
            model=j.model,
            comment=j.comment,
        )
        for j in first
    ]
    assert len(other_judge) == 0
    assert len(other_depth) == 0


def test_a_cache_file_is_the_same_bytes_every_time(
    game: list[Line], tmp_path: Path
) -> None:
    cache = JudgementCache("heuristic", 0)
    judged(game, cache=cache)

    cache.save(tmp_path / "a.jsonl.gz")
    cache.save(tmp_path / "b.jsonl.gz")

    assert (tmp_path / "a.jsonl.gz").read_bytes() == (
        tmp_path / "b.jsonl.gz"
    ).read_bytes()


def test_a_missing_cache_file_is_an_empty_cache(tmp_path: Path) -> None:
    assert len(JudgementCache.load(tmp_path / "none.jsonl.gz", "heuristic", 0)) == 0


@pytest.mark.parametrize(
    "content",
    [b"not gzip", b"", None],
    ids=["not-gzip", "empty-file", "wrong-format"],
)
def test_a_file_that_is_not_a_cache_is_refused(
    tmp_path: Path, content: bytes | None
) -> None:
    path = tmp_path / "bad.jsonl.gz"
    if content is None:
        header = {"type": "header", "format": CACHE_FORMAT + 1}
        path.write_bytes(gzip.compress(json.dumps(header).encode()))
    elif content == b"":
        path.write_bytes(gzip.compress(b""))
    else:
        path.write_bytes(content)

    with pytest.raises(ArenaError, match="not a cache"):
        JudgementCache.load(path, "heuristic", 0)


def test_a_cache_entry_that_lacks_a_field_is_refused(tmp_path: Path) -> None:
    header = {
        "type": "header",
        "format": CACHE_FORMAT,
        "judge": "heuristic",
        "plies": 0,
    }
    text = "\n".join([json.dumps(header), json.dumps({"k": "x"})])
    path = tmp_path / "bad.jsonl.gz"
    path.write_bytes(gzip.compress(text.encode()))

    with pytest.raises(ArenaError, match="not a cache"):
        JudgementCache.load(path, "heuristic", 0)


def test_a_cache_that_cannot_be_written_is_an_error(tmp_path: Path) -> None:
    blocked = tmp_path / "file"
    blocked.write_text("x")
    cache = JudgementCache("heuristic", 0)

    with pytest.raises(ArenaError, match="cannot write"):
        cache.save(blocked / "inside.jsonl.gz")


def test_a_play_step_where_no_decision_is_awaited_is_refused(game: list[Line]) -> None:
    broken = copy.deepcopy(game)
    opening = next(line for line in broken if line["type"] == "step")
    opening["kind"] = "play"
    opening["forced"] = False

    with pytest.raises(InvalidRecordError, match="no decision is awaited"):
        judged(broken)


def first_choice(lines: Sequence[Line]) -> Line:
    """Return the first play step with a choice."""
    return next(
        line
        for line in lines
        if line["type"] == "step" and line["kind"] == "play" and not line["forced"]
    )


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"n": "3"}, "no whole number n"),
        ({"notation": None}, "no text notation"),
        ({"calls": "none"}, "no list of calls"),
        ({"calls": ["x"]}, "no list of calls"),
        (
            {"command": {"type": "Roll", "side": "white", "dice": [1, 2]}},
            "submit a play",
        ),
        ({"command": None}, "no command"),
        (
            {"command": {"type": "SubmitPlay", "side": "white", "play_id": "0"}},
            "play_id",
        ),
    ],
)
def test_a_malformed_play_step_is_refused(
    game: list[Line], change: dict[str, object], message: str
) -> None:
    broken = copy.deepcopy(game)
    first_choice(broken).update(change)

    with pytest.raises(InvalidRecordError, match=message):
        judged(broken)
