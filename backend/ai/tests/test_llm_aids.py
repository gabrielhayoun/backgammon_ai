"""An engine's aids to the LLM players (BG-91): advice, examples and explanations.

The agent's side runs on in-memory clients (``ai_test_claude``) and a scripted
advisor, so no call leaves the process; the arena's advisor runs the committed
networks, and its bank is written from real recorded games.
"""

import asyncio
import gzip
import json
import random
from collections.abc import Sequence
from pathlib import Path

import pytest
from ai_test_claude import (
    ARENA,
    PLACEHOLDER_KEY,
    ScriptedClaude,
    answer_text,
    listed_plays,
    reply,
    request_for,
)
from ai_test_matches import awaiting_play
from ai_test_policies import ScriptedPolicy
from ai_test_tournament import heuristic_policy, play_lines, random_policy, write_record

from backgammon_ai.advice import Example, RankedPlay
from backgammon_ai.arena.instruments import Instruments
from backgammon_ai.arena.llm_aids import (
    ADVISOR_DEFAULT,
    EngineAdvisor,
    ExampleBank,
    write_bank,
)
from backgammon_ai.arena.llm_bots import SPECS, build_agent, strategy_corpus_ref
from backgammon_ai.arena.recording import CallCollector
from backgammon_ai.decisions import Action, DecisionRequest
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.llm.agent import ClaudeAgent, LlmAgent
from backgammon_ai.llm.errors import LlmCallError
from backgammon_ai.llm.prompt import (
    ADVICE_PLAYS,
    SYSTEM_PROMPT,
    advice_text,
    decision_message,
    examples_text,
    system_prompt,
)
from backgammon_ai.llm.settings import ClaudeSettings
from backgammon_ai.llm.strategy import Strategy
from backgammon_ai.notation import play_notation

OPENING = request_for(awaiting_play(ARENA))
"""White's opening 6-1 in an arena game: 13/7 8/7 is the book play."""

BOOK_PLAY = "13/7 8/7"

FALLBACK = ScriptedPolicy(play=0, cube=Action.DOUBLE, response=Action.DROP)

HAIKU = next(spec for spec in SPECS if spec.name == "claude-haiku-5-5")


class ReversedAdvisor:
    """Ranks the plays last first, with made-up values: a scripted engine."""

    label = "Test Engine, 0-ply"

    def rank(self, request: DecisionRequest) -> Sequence[RankedPlay]:
        """Return the plays from the last to the first, each 0.01 worse."""
        count = len(request.plays)
        return [
            RankedPlay(play_id=count - 1 - n, equity=0.5 - n / 100, win=0.6, gammon=0.1)
            for n in range(count)
        ]


class FixedExamples:
    """Returns the same solved positions for every decision."""

    def __init__(self, examples: Sequence[Example]) -> None:
        """Keep the examples."""
        self.examples = list(examples)

    def similar(self, request: DecisionRequest) -> Sequence[Example]:
        """Return the examples, whatever the decision."""
        del request
        return self.examples


STARTING = (0, *([0] * 5), 5, 0, 3, 0, 0, 0, 0, 5, *([0] * 10), 2, 0)
"""The starting counts, slot 0 borne off, 1 to 24 the points, 25 the bar."""


def example(best: str = "13/7 8/7", *, dice: tuple[int, int] = (6, 1)) -> Example:
    """Return a solved opening position."""
    return Example(
        on_roll=STARTING,
        opponent=STARTING,
        dice=dice,
        best=best,
        second="24/18 24/23",
        margin=0.1234,
    )


def agent(strategy: Strategy, client: ScriptedClaude, **aids: object) -> ClaudeAgent:
    """Return a Claude agent at ``strategy`` over ``client``."""
    return ClaudeAgent(
        client,
        settings=ClaudeSettings(),
        fallback=FALLBACK,
        strategy=strategy,
        **aids,  # type: ignore[arg-type]
    )


# ---------------------------------------------------------------------------- prompt


@pytest.mark.parametrize(
    ("strategy", "heading"),
    [
        ("advice", "\nEngine analysis\n"),
        ("examples", "\nSolved examples\n"),
        ("explain", "\nExplaining the engine's play\n"),
    ],
)
def test_each_aid_adds_one_section_to_the_frozen_system_prompt(
    strategy: Strategy, heading: str
) -> None:
    prompt = system_prompt(strategy)
    assert prompt.startswith(SYSTEM_PROMPT)
    assert prompt[len(SYSTEM_PROMPT) :].startswith(heading)
    assert system_prompt(strategy) is prompt
    assert len(prompt) - len(SYSTEM_PROMPT) < 1200


def test_the_explanation_replaces_the_comment_for_a_person_learning() -> None:
    extra = system_prompt("explain")[len(SYSTEM_PROMPT) :]
    assert "engine's first play as play_id" in extra
    assert "twenty-five words" in extra
    assert "Do not quote equities" in extra


def test_the_advice_shows_the_engine_top_plays_best_first() -> None:
    ranking = ReversedAdvisor().rank(OPENING)
    lines = advice_text(OPENING, ranking, "Test Engine, 0-ply").splitlines()
    last = len(OPENING.plays) - 1
    assert (
        lines[0] == "Engine analysis (Test Engine, 0-ply), its top plays, best first:"
    )
    assert len(lines) == 1 + ADVICE_PLAYS
    first = play_notation(OPENING.plays[last])
    assert lines[1] == f"- play {last}: {first}. Equity +0.500; wins 60%, gammons 10%."
    assert lines[2].endswith("Equity +0.490 (0.010 less); wins 60%, gammons 10%.")
    assert advice_text(OPENING, [], "Test Engine, 0-ply") == ""


def test_the_examples_are_numbered_in_the_reader_numbering() -> None:
    text = examples_text([example(), example("24/18 13/12")])
    lines = text.splitlines()
    assert lines[0].startswith("Solved examples:")
    assert lines[1] == (
        "1. Your checkers: 24:2 13:5 8:3 6:5, bar 0, off 0, pip count 167. "
        "Your opponent's: 19:5 17:3 12:5 1:2, bar 0, off 0, pip count 167. "
        "Best play: 13/7 8/7; the next best, 24/18 24/23, gives away 0.123."
    )
    assert lines[2].startswith("2. ")
    assert examples_text([]) == ""


# ----------------------------------------------------------------------------- agent


def test_advice_puts_the_analysis_between_the_dice_and_the_plays() -> None:
    client = ScriptedClaude(reply(answer_text(0)))
    asyncio.run(agent("advice", client, advisor=ReversedAdvisor()).decide(OPENING))
    (sent,) = client.requests
    lines = sent.message.splitlines()
    plain = decision_message(OPENING).splitlines()
    assert lines[:5] == plain[:5]
    assert lines[5].startswith("Engine analysis (Test Engine, 0-ply)")
    assert lines[5 + 1 + ADVICE_PLAYS] == "Legal plays:"
    assert listed_plays(sent.message) == listed_plays(decision_message(OPENING))
    assert sent.instructions == system_prompt("advice")


def test_with_advice_the_model_still_chooses() -> None:
    client = ScriptedClaude(reply(answer_text(0, "My own idea.")))
    decision = asyncio.run(
        agent("advice", client, advisor=ReversedAdvisor()).decide(OPENING)
    )
    assert decision.play_id == 0
    assert decision.comment is not None
    assert decision.comment.text == "My own idea."


def test_explain_plays_the_engine_first_play_with_the_model_comment() -> None:
    client = ScriptedClaude(reply(answer_text(0, "It builds the bar point.")))
    decision = asyncio.run(
        agent("explain", client, advisor=ReversedAdvisor()).decide(OPENING)
    )
    assert decision.play_id == len(OPENING.plays) - 1
    assert decision.comment is not None
    assert decision.comment.text == "It builds the bar point."
    (sent,) = client.requests
    assert sent.instructions == system_prompt("explain")
    assert "Engine analysis (Test Engine, 0-ply)" in sent.message


def test_explain_plays_the_engine_play_when_the_call_fails() -> None:
    client = ScriptedClaude(LlmCallError("the API is down"))
    decision = asyncio.run(
        agent("explain", client, advisor=ReversedAdvisor()).decide(OPENING)
    )
    assert decision.play_id == len(OPENING.plays) - 1
    assert decision.comment is None


def test_examples_show_the_solved_positions_and_none_add_nothing() -> None:
    client = ScriptedClaude(reply(answer_text(0)), reply(answer_text(0)))
    asyncio.run(
        agent("examples", client, examples=FixedExamples([example()])).decide(OPENING)
    )
    asyncio.run(agent("examples", client, examples=FixedExamples([])).decide(OPENING))
    shown, empty = client.requests
    assert "Solved examples:" in shown.message
    assert "1. Your checkers: 24:2 13:5 8:3 6:5" in shown.message
    assert empty.message == decision_message(OPENING)
    assert shown.instructions == system_prompt("examples")


def test_an_aid_without_its_source_is_refused() -> None:
    client = ScriptedClaude()
    with pytest.raises(InvalidConfigurationError, match="advice strategy needs"):
        agent("advice", client)
    with pytest.raises(InvalidConfigurationError, match="explain strategy needs"):
        agent("explain", client)
    with pytest.raises(InvalidConfigurationError, match="examples strategy needs"):
        agent("examples", client)


# --------------------------------------------------------------------------- advisor


@pytest.mark.parametrize("name", ["td-0ply", "td-1ply", ADVISOR_DEFAULT])
def test_the_advisor_ranks_every_play_once_with_the_book_opening_first(
    name: str,
) -> None:
    advisor = EngineAdvisor(name)
    ranking = advisor.rank(OPENING)
    assert sorted(play.play_id for play in ranking) == list(range(len(OPENING.plays)))
    equities = [play.equity for play in ranking]
    assert equities == sorted(equities, reverse=True)
    assert play_notation(OPENING.plays[ranking[0].play_id]) == BOOK_PLAY
    assert all(0 <= play.gammon <= play.win <= 1 for play in ranking)
    assert len(advisor.digest) == 16


def test_the_advisor_is_named_like_the_arena_bots() -> None:
    assert EngineAdvisor().label == "TD Expert Deep, 1-ply"
    assert EngineAdvisor("td-0ply").label == "TD Raw 80, 0-ply"
    for name in ("td-2ply", "pubeval", "td-nothing-1ply", "td-expert-80"):
        with pytest.raises(InvalidConfigurationError, match="an advisor is a TD bot"):
            EngineAdvisor(name)


# ------------------------------------------------------------------------------ bank


def bank_file(path: Path, lines: Sequence[dict[str, object]]) -> Path:
    """Write a bank's lines to ``path``, gzipped."""
    path.write_bytes(
        gzip.compress("".join(json.dumps(line) + "\n" for line in lines).encode())
    )
    return path


def line(on_roll: Sequence[int], dice: Sequence[int], best: str) -> dict[str, object]:
    """Return a bank line over the starting opponent."""
    return {
        "on_roll": list(on_roll),
        "opponent": list(STARTING),
        "dice": list(dice),
        "best": best,
        "second": "24/18 24/23",
        "margin": 0.05,
    }


def test_the_bank_finds_the_closest_positions_with_the_same_roll(
    tmp_path: Path,
) -> None:
    near = list(STARTING)
    near[13], near[12] = 4, 1
    far = list(STARTING)
    far[13], far[8], far[3], far[2] = 2, 2, 2, 2
    bank = ExampleBank.load(
        bank_file(
            tmp_path / "solved.jsonl.gz",
            [
                line(far, (6, 1), "far"),
                line(near, (6, 1), "near"),
                line(STARTING, (6, 1), "same"),
                line(STARTING, (6, 1), "same again"),
                line(STARTING, (5, 2), "other roll"),
            ],
        )
    )
    assert len(bank) == 4
    assert bank.label == "solved"
    assert len(bank.digest) == 16
    assert [found.best for found in bank.similar(OPENING)] == ["same", "near", "far"]
    assert [found.best for found in bank.similar(OPENING, count=1)] == ["same"]


def test_a_bank_that_is_not_one_is_refused(tmp_path: Path) -> None:
    with pytest.raises(InvalidConfigurationError, match="cannot be read"):
        ExampleBank.load(tmp_path / "missing.jsonl.gz")
    bad = tmp_path / "bad.jsonl.gz"
    bad.write_bytes(gzip.compress(b'{"on_roll": 3}\n'))
    with pytest.raises(InvalidConfigurationError, match="cannot be read"):
        ExampleBank.load(bad)
    with pytest.raises(InvalidConfigurationError, match="holds no position"):
        ExampleBank.load(bank_file(tmp_path / "empty.jsonl.gz", []))


def test_a_bank_written_from_recorded_games_solves_each_choice(tmp_path: Path) -> None:
    sessions = [
        play_lines(
            heuristic_policy(),
            random_policy(3),
            seed=3,
            index=index,
            names=("heuristic", "random"),
        )
        for index in range(2)
    ]
    records = write_record(
        tmp_path / "rec", "heuristic-vs-random", sessions, bots=("heuristic", "random")
    )
    out = tmp_path / "bank.jsonl.gz"
    written = write_bank(records, EngineAdvisor("td-0ply"), out)
    bank = ExampleBank.load(out)
    assert written > 10
    assert 0 < len(bank) <= written
    lines = gzip.decompress(out.read_bytes()).decode().splitlines()
    first = json.loads(lines[0])
    assert set(first) == {"on_roll", "opponent", "dice", "best", "second", "margin"}
    assert all(json.loads(text)["margin"] >= 0 for text in lines)


# ----------------------------------------------------------------------------- arena


def test_a_run_names_its_advisor_or_bank_and_refuses_a_wrong_pairing(
    tmp_path: Path,
) -> None:
    advice = strategy_corpus_ref(None, "advice")
    assert advice is not None
    assert (advice.label, len(advice.digest)) == (ADVISOR_DEFAULT, 16)
    explain = strategy_corpus_ref(None, "explain", advisor="td-1ply")
    assert explain is not None
    assert explain.label == "td-1ply"
    bank = bank_file(tmp_path / "b.jsonl.gz", [line(STARTING, (6, 1), "13/7 8/7")])
    examples = strategy_corpus_ref(None, "examples", bank=str(bank))
    assert examples is not None
    assert examples.label == "b"
    with pytest.raises(InvalidConfigurationError, match="needs --examples-bank"):
        strategy_corpus_ref(None, "examples")
    with pytest.raises(InvalidConfigurationError, match="--advisor goes with"):
        strategy_corpus_ref(None, "rag", advisor="td-1ply")
    with pytest.raises(InvalidConfigurationError, match="--examples-bank goes with"):
        strategy_corpus_ref(None, "advice", bank=str(bank))


def test_the_arena_builds_its_bot_with_the_advisor_or_the_bank(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BG_ANTHROPIC_API_KEY", PLACEHOLDER_KEY)
    source = random.Random(1)  # noqa: S311 - a bot ignores it
    bank = bank_file(tmp_path / "b.jsonl.gz", [line(STARTING, (6, 1), "13/7 8/7")])
    built = {
        strategy: build_agent(
            HAIKU,
            source,
            Instruments(
                collector=CallCollector(),
                strategy=strategy,
                strategy_corpus=strategy_corpus_ref(
                    None,
                    strategy,
                    advisor="td-0ply" if strategy == "explain" else None,
                    bank=str(bank) if strategy == "examples" else None,
                ),
            ),
        )
        for strategy in ("advice", "explain", "examples")
    }
    advice, explain, examples = built["advice"], built["explain"], built["examples"]
    assert isinstance(advice, LlmAgent)
    assert isinstance(explain, LlmAgent)
    assert isinstance(examples, LlmAgent)
    assert isinstance(advice.advisor, EngineAdvisor)
    assert advice.advisor.name == ADVISOR_DEFAULT
    assert isinstance(explain.advisor, EngineAdvisor)
    assert explain.advisor.name == "td-0ply"
    assert isinstance(examples.examples, ExampleBank)
    assert examples.advisor is None
