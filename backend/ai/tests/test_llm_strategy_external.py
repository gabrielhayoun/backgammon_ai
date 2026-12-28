"""A corpus outside the package for ``rag`` (BG-90): loader, retriever and agent.

The corpus here is invented text in a temporary folder, as a book's derived sections
would sit in ``documents/derived/``: no test reads a real book.
"""

import asyncio
from pathlib import Path

import pytest
from ai_test_claude import (
    ARENA,
    PLACEHOLDER_KEY,
    ScriptedClaude,
    answer_text,
    reply,
    request_for,
)
from ai_test_matches import awaiting_play
from ai_test_policies import ScriptedPolicy

from backgammon_ai.decisions import Action
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.llm.agent import ClaudeAgent
from backgammon_ai.llm.environment import (
    claude_agent_from_environ,
    openai_agent_from_environ,
)
from backgammon_ai.llm.prompt import system_prompt
from backgammon_ai.llm.settings import ClaudeSettings
from backgammon_ai.llm.strategy import Strategy
from backgammon_ai.llm.strategy.corpus import (
    CorpusError,
    Section,
    corpus_digest,
    load_corpus,
    load_external_corpus,
)
from backgammon_ai.llm.strategy.retriever import (
    NOTES_HEADING,
    Retriever,
    notes_for,
    retrieve,
)

OPENING = request_for(awaiting_play(ARENA))
"""White's opening 6-1 in an arena game."""

FALLBACK = ScriptedPolicy(play=-1, cube=Action.DOUBLE, response=Action.DROP)

FIRST = (
    "# Dice Notes (A. Writer, 1999), Chapter 1. Rules\n\n"
    "A local copy of a copyrighted book: never commit it.\n\n"
    "## The zebra opening\n\n"
    "Play the opening 6-1 with the zebra plan, which is invented for this test.\n\n"
    "## Counting pips\n\n"
    "A pip count adds the distance each checker has left to go home.\n"
)
SECOND = (
    "# Dice Notes (A. Writer, 1999), Chapter 2. Hits\n\n"
    "## Hit and run\n\n"
    "A hit that leaves a blot is a gamble; the quokka rule says to count the shots.\n"
)


def write_corpus(folder: Path, **files: str) -> Path:
    """Write section files into ``folder`` (the default two) and return it."""
    folder.mkdir(parents=True, exist_ok=True)
    named = files or {"01-rules": FIRST, "02-hits": SECOND}
    for name, text in named.items():
        (folder / f"{name}.md").write_text(text, encoding="utf-8")
    return folder


def ask(corpus: Path, strategy: str = "rag") -> ScriptedClaude:
    """Run one opening decision of a ``rag`` agent over ``corpus``."""
    client = ScriptedClaude(reply(answer_text(0)))
    agent = ClaudeAgent(
        client,
        settings=ClaudeSettings(),
        fallback=FALLBACK,
        strategy="rag" if strategy == "rag" else "none",
        strategy_corpus=corpus,
    )
    asyncio.run(agent.decide(OPENING))
    return client


def test_a_folder_is_read_as_a_corpus_with_a_label_and_a_digest(tmp_path: Path) -> None:
    corpus = load_external_corpus(write_corpus(tmp_path / "dice-notes"))

    assert corpus.label == "dice-notes"
    assert [(item.topic, item.title) for item in corpus.sections] == [
        ("Dice Notes (A. Writer, 1999), Chapter 1. Rules", "The zebra opening"),
        ("Dice Notes (A. Writer, 1999), Chapter 1. Rules", "Counting pips"),
        ("Dice Notes (A. Writer, 1999), Chapter 2. Hits", "Hit and run"),
    ]
    assert corpus.digest == corpus_digest(corpus.sections)
    assert len(corpus.digest) == 16


def test_the_digest_names_the_text_not_the_folder(tmp_path: Path) -> None:
    one = load_external_corpus(write_corpus(tmp_path / "one"))
    same = load_external_corpus(write_corpus(tmp_path / "two"))
    changed = load_external_corpus(
        write_corpus(
            tmp_path / "three", **{"01-rules": FIRST, "02-hits": SECOND + "x\n"}
        )
    )

    assert one.digest == same.digest
    assert one.digest != changed.digest
    assert one.label != same.label


def test_the_digest_tells_apart_where_a_section_ends() -> None:
    joined = [Section(topic="T", title="ab", text="c")]
    split = [Section(topic="T", title="a", text="bc")]

    assert corpus_digest(joined) != corpus_digest(split)


def test_a_folder_of_books_is_read_as_all_of_them_in_name_order(tmp_path: Path) -> None:
    write_corpus(tmp_path / "b-book", **{"01-hits": SECOND})
    write_corpus(tmp_path / "a-book", **{"01-rules": FIRST})
    (tmp_path / "notes.txt").write_text("not a book", encoding="utf-8")
    (tmp_path / "empty").mkdir()

    corpus = load_external_corpus(tmp_path)

    assert corpus.label == tmp_path.name
    assert [item.title for item in corpus.sections] == [
        "The zebra opening",
        "Counting pips",
        "Hit and run",
    ]


def test_something_that_is_not_a_corpus_is_refused(tmp_path: Path) -> None:
    with pytest.raises(CorpusError, match="is not a folder"):
        load_external_corpus(tmp_path / "missing")
    with pytest.raises(CorpusError, match="holds no section files"):
        load_external_corpus(tmp_path)
    (tmp_path / "book").mkdir()
    (tmp_path / "book" / "01-x.md").write_text("# T\n\n## S\n\n", encoding="utf-8")
    with pytest.raises(CorpusError, match="has no text"):
        load_external_corpus(tmp_path)


def test_the_retriever_of_another_corpus_returns_its_sections_only(
    tmp_path: Path,
) -> None:
    corpus = load_external_corpus(write_corpus(tmp_path / "book"))
    retriever = Retriever(corpus.sections)

    sections = retrieve(OPENING, retriever=retriever)

    assert {item.title for item in sections} <= {item.title for item in corpus.sections}
    assert sections[0].title == "The zebra opening"
    assert "- The zebra opening: Play the opening 6-1" in notes_for(
        OPENING, retriever=retriever
    )
    assert (
        notes_for(OPENING).splitlines()[0]
        == notes_for(OPENING, retriever=retriever).splitlines()[0]
    )


def test_the_packaged_notes_stay_the_default() -> None:
    packaged = [item.title for item in retrieve(OPENING)]
    explicit = [
        item.title for item in retrieve(OPENING, retriever=Retriever(load_corpus()))
    ]

    assert packaged == explicit
    assert packaged[0] == "Opening 6-1"


def test_rag_over_a_folder_puts_its_sections_in_the_message(tmp_path: Path) -> None:
    (sent,) = ask(write_corpus(tmp_path / "book")).requests

    assert NOTES_HEADING in sent.message
    assert (
        "- The zebra opening: Play the opening 6-1 with the zebra plan" in sent.message
    )
    assert "Opening aims" not in sent.message
    assert sent.instructions == system_prompt("rag")
    assert sent.message.index(NOTES_HEADING) < sent.message.index("Legal plays:")


def test_a_corpus_goes_with_rag_only(tmp_path: Path) -> None:
    folder = write_corpus(tmp_path / "book")
    strategies: list[Strategy] = ["none", "primer"]
    for strategy in strategies:
        with pytest.raises(
            InvalidConfigurationError, match="goes with the rag strategy"
        ):
            ClaudeAgent(
                ScriptedClaude(),
                settings=ClaudeSettings(),
                fallback=FALLBACK,
                strategy=strategy,
                strategy_corpus=folder,
            )


def test_a_folder_that_is_not_a_corpus_is_an_invalid_configuration(
    tmp_path: Path,
) -> None:
    with pytest.raises(InvalidConfigurationError, match="is not a folder"):
        ask(tmp_path / "missing")


def test_the_factories_pass_the_corpus_to_the_agents(tmp_path: Path) -> None:
    folder = write_corpus(tmp_path / "book")
    keyed = {"BG_ANTHROPIC_API_KEY": PLACEHOLDER_KEY}

    claude = claude_agent_from_environ(keyed, strategy="rag", strategy_corpus=folder)
    chat = openai_agent_from_environ({}, strategy="rag", strategy_corpus=folder)

    for agent in (claude, chat):
        assert agent.strategy_corpus == folder
        assert agent.retriever is not None
    assert claude_agent_from_environ(keyed, strategy="rag").retriever is None
