"""The strategy option in the arena (BG-86): the flag, the records, the report.

Every LLM bot here is the arena's real one (``llm_bots.build_agent``) on an in-memory
client, built from a dotenv file of placeholder keys: no call leaves the process.
"""

import io
import math
import random
from pathlib import Path

import pytest
from ai_test_claude import PLACEHOLDER_KEY, LastPlayClaude
from ai_test_tournament import (
    Line,
    call,
    heuristic_policy,
    play_lines,
    random_policy,
    write_record,
)

from backgammon_ai.agent import Agent
from backgammon_ai.arena.cli import main
from backgammon_ai.arena.games import ARENA_SETTINGS
from backgammon_ai.arena.instruments import Instruments
from backgammon_ai.arena.llm_bots import SPECS, build_agent, strategy_corpus_ref
from backgammon_ai.arena.llm_judge import Judge
from backgammon_ai.arena.llm_report import (
    build_report,
    compare_strategies,
    format_markdown,
    judge_games,
    load_games,
    quality_results,
    report_json,
)
from backgammon_ai.arena.options import STRATEGIES as ARENA_STRATEGIES
from backgammon_ai.arena.recording import (
    CallCollector,
    CorpusRef,
    InvalidRecordError,
    RecordWriter,
    read_record,
    settings_to_json,
    strategy_header,
)
from backgammon_ai.arena.registry import REGISTRY, AgentBot, Registry
from backgammon_ai.arena.stats import mean_interval
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.evaluators import HeuristicEvaluator
from backgammon_ai.llm import STRATEGIES, ClaudeAgent, LlmAgent, LlmRequest

HAIKU = next(spec for spec in SPECS if spec.name == "claude-haiku-5-5")
MODEL = "claude-haiku-5-5"
BENCHMARK = "td-1ply"
RAG_TITLE = "Strategy notes (general theory"

DOTENV = f"BG_ANTHROPIC_API_KEY={PLACEHOLDER_KEY}\n"


@pytest.fixture
def dotenv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Write a dotenv file of a placeholder key; restore the environment afterwards."""
    monkeypatch.setenv("BG_ANTHROPIC_API_KEY", "x")
    monkeypatch.delenv("BG_ANTHROPIC_API_KEY")
    path = tmp_path / "keys.env"
    path.write_text(DOTENV, encoding="utf-8")
    return path


def fake_llm(sent: list[LlmRequest]) -> AgentBot:
    """Return the arena's Haiku bot on a client that keeps what it is sent."""

    def build(source: random.Random, instruments: Instruments | None = None) -> Agent:
        agent = build_agent(HAIKU, source, instruments)
        assert isinstance(agent, LlmAgent)
        client = LastPlayClaude()
        client.requests = sent
        agent.client = client
        return agent

    return AgentBot(name="fake", summary="A fake.", build=build, instrumented=build)


def run(
    registry: Registry, *argv: str, tmp_path: Path, dotenv: Path
) -> tuple[int, str, str]:
    """Run the arena on a recorded, ledgered run; return status, output, errors."""
    stdout, stderr = io.StringIO(), io.StringIO()
    status = main(
        [
            *argv,
            "--env-file",
            str(dotenv),
            "--record",
            str(tmp_path / "rec"),
            "--spend-ledger",
            str(tmp_path / "ledger.json"),
        ],
        registry=registry,
        stdin=io.StringIO(),
        stdout=stdout,
        stderr=stderr,
    )
    return status, stdout.getvalue(), stderr.getvalue()


def headers(tmp_path: Path) -> dict[str, dict[str, object]]:
    """Return the header of each record file of a run, by file name."""
    return {
        path.name: dict(read_record(path).header)
        for path in sorted((tmp_path / "rec").glob("*.jsonl.gz"))
    }


def test_the_arena_and_the_llm_package_agree_on_the_strategy_words() -> None:
    assert ARENA_STRATEGIES == STRATEGIES
    assert STRATEGIES == ("none", "rag", "primer", "advice", "examples", "explain")


def test_a_strategy_header_is_empty_for_none_so_old_records_stay_the_same() -> None:
    assert strategy_header("none") == {}
    assert strategy_header("rag") == {"strategy": "rag"}


@pytest.mark.parametrize("strategy", ["rag", "primer"])
def test_a_series_gives_its_llm_bot_the_strategy_and_the_record_names_it(
    strategy: str, tmp_path: Path, dotenv: Path
) -> None:
    sent: list[LlmRequest] = []
    registry = REGISTRY.with_bot(fake_llm(sent))

    status, _, _ = run(
        registry,
        "fake",
        "heuristic",
        "--games",
        "1",
        "--seed",
        "1",
        "--strategy",
        strategy,
        tmp_path=tmp_path,
        dotenv=dotenv,
    )

    assert status == 0
    ((_, header),) = headers(tmp_path).items()
    assert header["strategy"] == strategy
    assert sent
    in_message = [RAG_TITLE in request.message for request in sent]
    in_prompt = ["Strategy notes" in request.instructions for request in sent]
    assert all(in_message) == (strategy == "rag")
    assert all(in_prompt)


def test_a_series_without_a_strategy_is_what_it_was_before_the_option(
    tmp_path: Path, dotenv: Path
) -> None:
    sent: list[LlmRequest] = []
    registry = REGISTRY.with_bot(fake_llm(sent))

    status, _, _ = run(
        registry,
        "fake",
        "heuristic",
        "--games",
        "1",
        "--seed",
        "1",
        tmp_path=tmp_path,
        dotenv=dotenv,
    )

    assert status == 0
    ((_, header),) = headers(tmp_path).items()
    assert "strategy" not in header
    assert sent
    assert not any(
        "Strategy notes" in request.instructions + request.message for request in sent
    )


def test_a_series_of_two_policies_names_no_strategy(
    tmp_path: Path, dotenv: Path
) -> None:
    status, _, _ = run(
        REGISTRY,
        "random",
        "heuristic",
        "--games",
        "1",
        "--seed",
        "1",
        "--strategy",
        "rag",
        tmp_path=tmp_path,
        dotenv=dotenv,
    )

    assert status == 0
    ((_, header),) = headers(tmp_path).items()
    assert "strategy" not in header


def test_a_round_robin_names_the_strategy_in_the_pairs_that_hold_an_llm_bot(
    tmp_path: Path, dotenv: Path
) -> None:
    sent: list[LlmRequest] = []
    registry = REGISTRY.with_bot(fake_llm(sent))

    status, _, _ = run(
        registry,
        "roundrobin",
        "fake",
        "heuristic",
        "random",
        "--money",
        "--duplicate",
        "--games",
        "2",
        "--seed",
        "1",
        "--workers",
        "2",
        "--strategy",
        "rag",
        tmp_path=tmp_path,
        dotenv=dotenv,
    )

    assert status == 0
    found = {name: header.get("strategy") for name, header in headers(tmp_path).items()}
    assert found == {
        "fake-vs-heuristic-001.jsonl.gz": "rag",
        "fake-vs-random-001.jsonl.gz": "rag",
        "heuristic-vs-random-001.jsonl.gz": None,
    }
    assert sent
    assert all(RAG_TITLE in request.message for request in sent)


def test_a_strategy_changes_neither_the_dice_nor_the_games_it_is_played_on(
    tmp_path: Path, dotenv: Path
) -> None:
    """The first opening of a pair is the same with and without notes."""
    plain, noted = tmp_path / "plain", tmp_path / "noted"
    for folder, extra in ((plain, ()), (noted, ("--strategy", "rag"))):
        sent: list[LlmRequest] = []
        status, _, _ = run(
            REGISTRY.with_bot(fake_llm(sent)),
            "roundrobin",
            "fake",
            "heuristic",
            "--money",
            "--duplicate",
            "--games",
            "2",
            "--seed",
            "5",
            *extra,
            tmp_path=folder,
            dotenv=dotenv,
        )
        assert status == 0

    def openings(folder: Path) -> list[object]:
        (path,) = (folder / "rec").glob("*.jsonl.gz")
        return [
            line["command"]
            for line in read_record(path).lines
            if line["type"] == "step" and line["kind"] == "opening"
        ]

    assert openings(plain) == openings(noted)


def test_the_strategy_option_refuses_a_word_it_does_not_know() -> None:
    stderr = io.StringIO()

    status = main(
        ["random", "heuristic", "--strategy", "embeddings"],
        registry=REGISTRY,
        stdin=io.StringIO(),
        stdout=io.StringIO(),
        stderr=stderr,
    )

    assert status == 2
    assert "--strategy: invalid choice: 'embeddings'" in stderr.getvalue()


def test_the_arena_builds_its_bot_with_the_instruments_strategy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BG_ANTHROPIC_API_KEY", PLACEHOLDER_KEY)
    source = random.Random(1)  # noqa: S311 - a bot ignores it

    agents = {
        strategy: build_agent(
            HAIKU, source, Instruments(collector=CallCollector(), strategy=strategy)
        )
        for strategy in ("none", "rag", "primer")
    }

    assert {name: agent.strategy for name, agent in agents.items()} == {  # type: ignore[attr-defined]
        "none": "none",
        "rag": "rag",
        "primer": "primer",
    }
    assert isinstance(agents["rag"], ClaudeAgent)
    assert build_agent(HAIKU, source).strategy == "none"  # type: ignore[attr-defined]


def test_the_arena_refuses_a_strategy_the_llm_package_does_not_know(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BG_ANTHROPIC_API_KEY", PLACEHOLDER_KEY)

    with pytest.raises(
        InvalidConfigurationError,
        match="none, rag, primer, advice, examples or explain",
    ):
        build_agent(
            HAIKU,
            random.Random(1),  # noqa: S311 - a bot ignores it
            Instruments(collector=CallCollector(), strategy="embeddings"),
        )


# ---------------------------------------------------------------------------- report


def record(directory: Path, *, strategy: str, seed: int, games: int = 6) -> list[Path]:
    """Record real games of the heuristic bot (the model) against a random one."""
    sessions: list[list[Line]] = []
    for index in range(games):
        names = (MODEL, BENCHMARK) if index % 2 == 0 else (BENCHMARK, MODEL)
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
                calls_for={MODEL: call(cost=0.02)},
            )
        )
    return write_record(
        directory,
        f"{MODEL}-vs-{BENCHMARK}",
        sessions,
        bots=(MODEL, BENCHMARK),
        strategy=strategy,
    )


@pytest.fixture
def both(tmp_path: Path) -> tuple[Path, Path]:
    """Return the folders of a baseline run and of a ``rag`` run of the same pair."""
    baseline, noted = tmp_path / "b1-baseline", tmp_path / "r1-rag"
    record(baseline, strategy="none", seed=1)
    record(noted, strategy="rag", seed=2)
    return baseline, noted


def test_a_strategy_record_labels_the_bots_that_asked_a_model(
    both: tuple[Path, Path],
) -> None:
    baseline, noted = (load_games([folder]) for folder in both)

    assert {game.strategy for game in baseline} == {"none"}
    assert {game.strategy for game in noted} == {"rag"}
    assert {game.pair for game in baseline} == {(MODEL, BENCHMARK)}
    assert {game.pair for game in noted} == {(f"{MODEL} [rag]", BENCHMARK)}
    for game in noted:
        assert {game.white, game.black} == {f"{MODEL} [rag]", BENCHMARK}
        assert game.winner in {game.white, game.black}
    assert [game.slot for game in noted] == [0, 0, 1, 1, 2, 2]


def test_a_game_without_duplicate_dice_is_its_own_slot(tmp_path: Path) -> None:
    sessions = [
        play_lines(
            heuristic_policy(),
            random_policy(1),
            index=index,
            names=(MODEL, BENCHMARK),
            calls_for={MODEL: call()},
        )
        for index in range(3)
    ]
    write_record(tmp_path, "single", sessions, bots=(MODEL, BENCHMARK), duplicate=False)

    assert [game.slot for game in load_games([tmp_path])] == [0, 1, 2]


def test_a_strategy_header_that_is_not_a_word_is_refused(tmp_path: Path) -> None:
    writer = RecordWriter(
        tmp_path,
        "bad",
        {
            "kind": "roundrobin",
            "bots": [MODEL, BENCHMARK],
            "seed": 1,
            "duplicate": True,
            "settings": settings_to_json(ARENA_SETTINGS),
            "strategy": 7,
        },
    )
    writer.write(
        play_lines(heuristic_policy(), random_policy(1), names=(MODEL, BENCHMARK))
    )
    writer.close()

    with pytest.raises(InvalidRecordError, match="strategy that is not a text"):
        load_games([tmp_path])


def test_each_strategy_bot_is_compared_with_its_baseline_over_the_same_slots(
    both: tuple[Path, Path],
) -> None:
    games = load_games(list(both))

    (comparison,) = compare_strategies(games)

    assert (comparison.bot, comparison.baseline) == (f"{MODEL} [rag]", MODEL)
    assert (comparison.strategy, comparison.opponent) == ("rag", BENCHMARK)
    assert comparison.units == 3
    by_slot: dict[str, dict[int, list[int]]] = {MODEL: {}, f"{MODEL} [rag]": {}}
    for game in games:
        label = MODEL if game.strategy == "none" else f"{MODEL} [rag]"
        by_slot[label].setdefault(game.slot, []).append(game.points_for(label))
    means = {
        label: [sum(values) / len(values) for _, values in sorted(slots.items())]
        for label, slots in by_slot.items()
    }
    differences = [
        noted - plain
        for noted, plain in zip(means[f"{MODEL} [rag]"], means[MODEL], strict=True)
    ]
    assert comparison.difference == pytest.approx(sum(differences) / 3)
    assert comparison.points == pytest.approx(sum(means[f"{MODEL} [rag]"]) / 3)
    assert comparison.baseline_points == pytest.approx(sum(means[MODEL]) / 3)
    assert comparison.interval == mean_interval(differences)
    assert comparison.quality is None


def test_a_single_shared_slot_has_a_difference_and_no_interval(
    tmp_path: Path,
) -> None:
    record(tmp_path / "a", strategy="none", seed=1, games=2)
    record(tmp_path / "b", strategy="primer", seed=2, games=2)

    (comparison,) = compare_strategies(load_games([tmp_path]))

    assert (comparison.units, comparison.strategy) == (1, "primer")
    assert comparison.interval is None


def test_bots_with_no_shared_slot_or_no_baseline_are_not_compared(
    tmp_path: Path,
) -> None:
    record(tmp_path / "only-noted", strategy="rag", seed=2)
    assert compare_strategies(load_games([tmp_path])) == ()
    assert compare_strategies(load_games([tmp_path / "only-noted"])) == ()


def test_a_report_of_a_baseline_alone_has_no_comparison_section(
    both: tuple[Path, Path],
) -> None:
    report = build_report(load_games([both[0]]))

    assert report.comparisons == ()
    assert "without strategy notes" not in format_markdown(report)
    assert '"strategy_comparisons": []' in report_json(report)


def test_the_judge_adds_the_difference_in_equity_lost_with_its_interval(
    both: tuple[Path, Path],
) -> None:
    games = load_games(list(both))
    judgements = judge_games(games, Judge(HeuristicEvaluator(), plies=0))
    quality = {item.bot: item for item in quality_results(judgements)}
    plain, noted = quality[MODEL], quality[f"{MODEL} [rag]"]

    (comparison,) = compare_strategies(games, quality.values())

    found = comparison.quality
    assert found is not None
    assert found.loss == noted.mean_loss
    assert found.baseline_loss == plain.mean_loss
    assert found.difference == pytest.approx(noted.mean_loss - plain.mean_loss)
    assert plain.loss_se is not None
    assert noted.loss_se is not None
    margin = 1.959964 * math.hypot(plain.loss_se, noted.loss_se)
    assert found.interval is not None
    assert found.interval.low == pytest.approx(found.difference - margin, abs=1e-4)
    assert found.interval.high == pytest.approx(found.difference + margin, abs=1e-4)
    assert found.blunder_rate == noted.blunder_rate
    assert found.baseline_hit_rate == plain.hit_rate
    assert found.judge_hit_rate == noted.judge_hit_rate


def test_one_game_of_each_has_a_loss_difference_and_no_interval(
    tmp_path: Path,
) -> None:
    record(tmp_path / "a", strategy="none", seed=1, games=1)
    record(tmp_path / "b", strategy="rag", seed=2, games=1)
    games = load_games([tmp_path])
    quality = quality_results(judge_games(games, Judge(HeuristicEvaluator(), plies=0)))

    (comparison,) = compare_strategies(games, quality)

    assert comparison.quality is not None
    assert comparison.quality.interval is None
    assert comparison.interval is None


def test_a_bot_the_judge_did_not_see_leaves_the_quality_out(
    both: tuple[Path, Path],
) -> None:
    games = load_games(list(both))
    only_the_baseline = quality_results(
        judge_games(
            [game for game in games if game.strategy == "none"],
            Judge(HeuristicEvaluator(), plies=0),
        )
    )

    (comparison,) = compare_strategies(games, only_the_baseline)

    assert comparison.quality is None


def test_the_markdown_and_the_json_hold_the_comparison(
    both: tuple[Path, Path],
) -> None:
    games = load_games(list(both))
    judgements = judge_games(games, Judge(HeuristicEvaluator(), plies=0))
    report = build_report(games, judgements, judge="a heuristic judge")

    text = format_markdown(report)
    document = report_json(report)

    assert "### Against the same model without strategy notes" in text
    row = next(
        line
        for line in text.splitlines()
        if line.startswith(f"| `{MODEL} [rag]` | `{BENCHMARK}`")
    )
    assert "| 3 |" in row
    assert " to " in row
    assert '"strategy_comparisons": [' in document
    assert f'"bot": "{MODEL} [rag]"' in document
    assert '"quality": {' in document
    assert len(report.comparisons) == 1


def test_a_report_without_the_judge_leaves_the_quality_cells_empty(
    both: tuple[Path, Path],
) -> None:
    report = build_report(load_games(list(both)))

    row = next(
        line
        for line in format_markdown(report).splitlines()
        if line.startswith(f"| `{MODEL} [rag]` | `{BENCHMARK}`")
    )
    assert row.endswith("|  |  |  |  |")
    assert '"quality": null' in report_json(report)


def test_the_two_runs_are_two_bots_in_the_tables(both: tuple[Path, Path]) -> None:
    report = build_report(load_games(list(both)))

    assert {result.bot for result in report.bots} == {
        MODEL,
        f"{MODEL} [rag]",
        BENCHMARK,
    }
    assert {cost.bot for cost in report.costs} == {MODEL, f"{MODEL} [rag]"}


# ------------------------------------------------------------------- a corpus (BG-90)

BOOK_SECTION = (
    "# Dice Notes (A. Writer, 1999), Chapter 1. Rules\n\n"
    "## The zebra opening\n\n"
    "Play the opening 6-1 with the zebra plan, which is invented for this test.\n"
)


@pytest.fixture
def book(tmp_path: Path) -> Path:
    """Return a folder holding an invented one-section corpus, labelled ``book``."""
    folder = tmp_path / "book"
    folder.mkdir()
    (folder / "01-rules.md").write_text(BOOK_SECTION, encoding="utf-8")
    return folder


def corpus_ref(folder: Path) -> CorpusRef:
    """Return what the arena makes of ``--strategy-corpus FOLDER``."""
    ref = strategy_corpus_ref(str(folder), "rag")
    assert ref is not None
    return ref


def test_a_header_names_a_corpus_by_its_label_and_digest_never_by_its_text(
    book: Path,
) -> None:
    ref = corpus_ref(book)

    header = strategy_header("rag", ref)

    assert header == {
        "strategy": "rag",
        "strategy_corpus": {"label": "book", "digest": ref.digest},
    }
    assert str(book) not in str(header)
    assert "zebra" not in str(header)
    assert strategy_header("none", ref) == {}
    assert strategy_header("rag") == {"strategy": "rag"}


def test_the_corpus_of_a_run_is_checked_before_any_call(
    book: Path, tmp_path: Path
) -> None:
    assert strategy_corpus_ref(None, "rag") is None
    assert strategy_corpus_ref(None, "none") is None
    ref = corpus_ref(book)
    assert (ref.path, ref.label, len(ref.digest)) == (str(book), "book", 16)
    with pytest.raises(InvalidConfigurationError, match="goes with --strategy rag"):
        strategy_corpus_ref(str(book), "none")
    with pytest.raises(InvalidConfigurationError, match="goes with --strategy rag"):
        strategy_corpus_ref(str(book), "primer")
    with pytest.raises(InvalidConfigurationError, match="is not a folder"):
        strategy_corpus_ref(str(tmp_path / "missing"), "rag")


def test_the_arena_builds_its_bot_over_the_instruments_corpus(
    book: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BG_ANTHROPIC_API_KEY", PLACEHOLDER_KEY)
    instruments = Instruments(
        collector=CallCollector(), strategy="rag", strategy_corpus=corpus_ref(book)
    )

    agent = build_agent(HAIKU, random.Random(1), instruments)  # noqa: S311

    assert isinstance(agent, LlmAgent)
    assert agent.strategy_corpus == book
    assert agent.retriever is not None
    plain = build_agent(HAIKU, random.Random(1), None)  # noqa: S311
    assert isinstance(plain, LlmAgent)
    assert plain.retriever is None


def test_a_series_over_a_corpus_reads_it_and_the_record_names_it(
    book: Path, tmp_path: Path, dotenv: Path
) -> None:
    sent: list[LlmRequest] = []

    status, _, _ = run(
        REGISTRY.with_bot(fake_llm(sent)),
        "fake",
        "heuristic",
        "--games",
        "1",
        "--seed",
        "1",
        "--strategy",
        "rag",
        "--strategy-corpus",
        str(book),
        tmp_path=tmp_path,
        dotenv=dotenv,
    )

    assert status == 0
    ((_, header),) = headers(tmp_path).items()
    ref = corpus_ref(book)
    assert header["strategy"] == "rag"
    assert header["strategy_corpus"] == {"label": "book", "digest": ref.digest}
    assert sent
    assert all(RAG_TITLE in request.message for request in sent)
    assert any("zebra" in request.message for request in sent)
    assert not any("Opening aims" in request.message for request in sent)


def test_a_round_robin_over_a_corpus_names_it_in_the_pairs_that_hold_an_llm_bot(
    book: Path, tmp_path: Path, dotenv: Path
) -> None:
    sent: list[LlmRequest] = []

    status, _, _ = run(
        REGISTRY.with_bot(fake_llm(sent)),
        "roundrobin",
        "fake",
        "heuristic",
        "random",
        "--money",
        "--duplicate",
        "--games",
        "2",
        "--seed",
        "1",
        "--workers",
        "2",
        "--strategy",
        "rag",
        "--strategy-corpus",
        str(book),
        tmp_path=tmp_path,
        dotenv=dotenv,
    )

    assert status == 0
    found = {
        name: header.get("strategy_corpus")
        for name, header in headers(tmp_path).items()
    }
    expected = {"label": "book", "digest": corpus_ref(book).digest}
    assert found == {
        "fake-vs-heuristic-001.jsonl.gz": expected,
        "fake-vs-random-001.jsonl.gz": expected,
        "heuristic-vs-random-001.jsonl.gz": None,
    }
    assert any("zebra" in request.message for request in sent)


@pytest.mark.parametrize("command", [(), ("roundrobin",)])
def test_a_corpus_without_rag_or_not_a_folder_is_a_usage_error_before_any_play(
    command: tuple[str, ...], book: Path, tmp_path: Path, dotenv: Path
) -> None:
    bots = ("fake", "heuristic")
    for extra, message in (
        (("--strategy-corpus", str(book)), "goes with --strategy rag"),
        (
            ("--strategy", "rag", "--strategy-corpus", str(tmp_path / "x")),
            "not a folder",
        ),
    ):
        sent: list[LlmRequest] = []
        status, _, errors = run(
            REGISTRY.with_bot(fake_llm(sent)),
            *command,
            *bots,
            "--games",
            "1",
            *extra,
            tmp_path=tmp_path,
            dotenv=dotenv,
        )

        assert status == 2
        assert message in errors
        assert sent == []


def test_a_corpus_is_ignored_by_a_run_of_two_policies(
    book: Path, tmp_path: Path, dotenv: Path
) -> None:
    status, _, _ = run(
        REGISTRY,
        "random",
        "heuristic",
        "--games",
        "1",
        "--seed",
        "1",
        "--strategy-corpus",
        str(book),
        tmp_path=tmp_path,
        dotenv=dotenv,
    )

    assert status == 0
    ((_, header),) = headers(tmp_path).items()
    assert "strategy_corpus" not in header


def record_with_corpus(directory: Path, ref: CorpusRef, *, seed: int) -> list[Path]:
    """Record the games of a ``rag`` run over a corpus, as ``record`` does for notes."""
    sessions = [
        play_lines(
            *(
                (heuristic_policy(), random_policy(seed))
                if index % 2 == 0
                else (random_policy(seed), heuristic_policy())
            ),
            seed=seed,
            index=index,
            names=(MODEL, BENCHMARK) if index % 2 == 0 else (BENCHMARK, MODEL),
            calls_for={MODEL: call(cost=0.02)},
        )
        for index in range(6)
    ]
    return write_record(
        directory,
        f"{MODEL}-vs-{BENCHMARK}",
        sessions,
        bots=(MODEL, BENCHMARK),
        strategy="rag",
        corpus=ref,
    )


def test_a_run_over_a_corpus_is_its_own_bot_beside_the_notes_and_the_baseline(
    book: Path, tmp_path: Path
) -> None:
    ref = corpus_ref(book)
    record(tmp_path / "b1", strategy="none", seed=1)
    record(tmp_path / "r1", strategy="rag", seed=2)
    record_with_corpus(tmp_path / "m1", ref, seed=3)
    games = load_games([tmp_path])

    labels = {game.strategy for game in games}
    comparisons = compare_strategies(games)

    assert labels == {"none", "rag", "rag:book"}
    assert {name for game in games for name in game.pair} == {
        MODEL,
        BENCHMARK,
        f"{MODEL} [rag]",
        f"{MODEL} [rag:book]",
    }
    assert sorted((item.bot, item.baseline, item.strategy) for item in comparisons) == [
        (f"{MODEL} [rag:book]", MODEL, "rag:book"),
        (f"{MODEL} [rag:book]", f"{MODEL} [rag]", "rag:book"),
        (f"{MODEL} [rag]", MODEL, "rag"),
    ]
    assert all(item.units == 3 for item in comparisons)
    text = format_markdown(build_report(games))
    assert f"`{MODEL} [rag:book]` against `{MODEL} [rag]`" in text
    assert f"| `{MODEL} [rag:book]` | `{BENCHMARK}` |" in text


def test_a_corpus_run_with_no_notes_run_is_compared_with_the_baseline_only(
    book: Path, tmp_path: Path
) -> None:
    record(tmp_path / "b1", strategy="none", seed=1)
    record_with_corpus(tmp_path / "m1", corpus_ref(book), seed=3)

    comparisons = compare_strategies(load_games([tmp_path]))

    assert [(item.bot, item.baseline) for item in comparisons] == [
        (f"{MODEL} [rag:book]", MODEL)
    ]


def test_a_corpus_header_without_a_label_is_refused(tmp_path: Path) -> None:
    writer = RecordWriter(
        tmp_path,
        "bad",
        {
            "kind": "roundrobin",
            "bots": [MODEL, BENCHMARK],
            "seed": 1,
            "duplicate": True,
            "settings": settings_to_json(ARENA_SETTINGS),
            "strategy": "rag",
            "strategy_corpus": "book",
        },
    )
    writer.write(
        play_lines(heuristic_policy(), random_policy(1), names=(MODEL, BENCHMARK))
    )
    writer.close()

    with pytest.raises(InvalidRecordError, match="strategy corpus without a label"):
        load_games([tmp_path])
