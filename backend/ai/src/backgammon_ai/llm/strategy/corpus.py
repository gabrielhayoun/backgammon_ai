"""The strategy corpus: Markdown notes, read as short titled sections (BG-86).

The notes are original: written for this project, from general and widely known
backgammon theory, and not taken from any one book. They sit beside this module as
Markdown files named ``NN-topic.md``, each with:

- one ``#`` heading, the topic;
- a provenance note under it, which says so (it is not a section);
- ``##`` sections, each one idea that can stand alone, in the numbering of the prompt
  (the mover's points 1 to 24).

:func:`load_corpus` reads them once, in file order, and :func:`corpus_text` writes the
whole corpus as one text, the primer of the ``primer`` strategy.

>>> sections = load_corpus()
>>> sections[0].topic, sections[0].title
('Openings', 'Opening aims')
"""

import re
from dataclasses import dataclass
from functools import cache
from importlib import resources
from importlib.resources.abc import Traversable
from typing import Final

from backgammon_ai.llm.errors import LlmError

__all__ = [
    "CorpusError",
    "Section",
    "corpus_text",
    "load_corpus",
    "parse_sections",
    "read_corpus",
]

_FILE: Final = re.compile(r"\d\d-[a-z-]+\.md")
"""The name of a corpus file: a number, a topic and ``.md``."""


class CorpusError(LlmError, ValueError):
    """A corpus file is not what the loader reads: no topic, or an empty section."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Section:
    """One short, titled note of the corpus.

    :param topic: The heading of the file it comes from.
    :param title: Its own heading.
    :param text: Its text, its paragraphs joined by single spaces.
    """

    topic: str
    title: str
    text: str


@cache
def load_corpus() -> tuple[Section, ...]:
    """Read the corpus that ships with the package, once.

    :return: Every section, in file order and then in section order.
    :raises CorpusError: As :func:`read_corpus` does.
    """
    return read_corpus(resources.files(__package__))


def read_corpus(folder: Traversable) -> tuple[Section, ...]:
    """Read the corpus files of a folder.

    :param folder: A folder, such as the package's resources or a path.
    :return: Every section of its ``NN-topic.md`` files, in file order and then in
        section order.
    :raises CorpusError: If a file has no ``#`` heading before its sections, a section
        has no text, or the folder holds no section.
    """
    names = sorted(item.name for item in folder.iterdir() if _FILE.fullmatch(item.name))
    sections = [
        section
        for name in names
        for section in parse_sections(name, (folder / name).read_text(encoding="utf-8"))
    ]
    if not sections:
        msg = "the strategy corpus holds no section"
        raise CorpusError(msg)
    return tuple(sections)


def parse_sections(name: str, text: str) -> list[Section]:
    """Split one file into its sections.

    :param name: The file's name, for the messages.
    :param text: Its Markdown.
    :raises CorpusError: If it has no ``#`` heading, or a section has no text.
    """
    topic: str | None = None
    found: list[tuple[str, list[str]]] = []
    for line in text.splitlines():
        if line.startswith("## "):
            found.append((line[3:].strip(), []))
        elif line.startswith("# "):
            topic = line[2:].strip()
        elif found and line.strip():
            found[-1][1].append(line.strip())
    if topic is None:
        msg = f"the corpus file {name} has no # heading for its topic"
        raise CorpusError(msg)
    sections = []
    for title, lines in found:
        if not lines:
            msg = f"the section {title!r} of {name} has no text"
            raise CorpusError(msg)
        sections.append(Section(topic=topic, title=title, text=" ".join(lines)))
    return sections


def corpus_text() -> str:
    """Write the whole corpus as one text: each topic, then its titled sections."""
    parts: list[str] = []
    topic = ""
    for section in load_corpus():
        if section.topic != topic:
            topic = section.topic
            parts.append(f"{topic}\n")
        parts.append(f"{section.title}: {section.text}\n")
    return "\n".join(parts)
