"""Renders the match-flow page's generated parts from the transition table.

The page ``.knowledge/01-game-domain/05-match-flow.md`` shows the transition table
twice: as a Mermaid state diagram and as a Markdown table. Both are generated from
:data:`~backgammon_engine.match.transitions.TRANSITIONS`. Run this module to rewrite
them after a change to the table::

    uv run python backend/engine/tests/match_flow_page.py

``test_match_flow_page.py`` fails whenever the page and the table disagree. The tests
import this module as ``match_flow_page``.
"""

import re
from pathlib import Path
from typing import Final

from backgammon_engine.match.transitions import (
    TRANSITIONS,
    Transition,
    command_name,
    state_diagram,
)

PAGE: Final = (
    Path(__file__).resolve().parents[3]
    / ".knowledge"
    / "01-game-domain"
    / "05-match-flow.md"
)
"""The match-flow page in the knowledge base."""

TABLE_HEADER: Final = "| Phase | Command | Events | Next phase |"

_DIAGRAM: Final = re.compile(r"```mermaid\nstateDiagram-v2\n.*?\n```", re.DOTALL)
_TABLE: Final = re.compile(re.escape(TABLE_HEADER) + r"\n(?:\|.*\n)*")


def render_diagram() -> str:
    """Return the state diagram as a fenced Mermaid block."""
    return f"```mermaid\n{state_diagram()}\n```"


def render_table() -> str:
    """Return the transition table as Markdown, one line per row, newline-ended."""
    lines = [TABLE_HEADER, "|---|---|---|---|", *map(_line, TRANSITIONS)]
    return "\n".join(lines) + "\n"


def _line(row: Transition) -> str:
    """Write one row of the transition table as a line of the Markdown table."""
    phase = "no match yet" if row.phase is None else f"`{row.phase.name}`"
    command = f"`{command_name(row.command)}`" + (f" ({row.case})" if row.case else "")
    events = ", ".join(f"`{event.__name__}`" for event in row.events)
    return f"| {phase} | {command} | {events} | `{row.next_phase.name}` |"


def render_page(page: str) -> str:
    """Return ``page`` with its diagram and its table generated afresh.

    :param page: The page's Markdown.
    :raises ValueError: If the page does not hold exactly one state diagram (a
        ``mermaid`` block starting with ``stateDiagram-v2``) and one transition table
        (starting with :data:`TABLE_HEADER`).
    """
    for name, pattern, fresh in (
        ("state diagram", _DIAGRAM, render_diagram()),
        ("transition table", _TABLE, render_table()),
    ):
        spans = [match.span() for match in pattern.finditer(page)]
        if len(spans) != 1:
            msg = f"the page should hold one {name} to regenerate, not {len(spans)}"
            raise ValueError(msg)
        ((start, end),) = spans
        page = page[:start] + fresh + page[end:]
    return page


def main() -> None:
    """Rewrite the page's diagram and table from the current transition table."""
    PAGE.write_text(render_page(PAGE.read_text(encoding="utf-8")), encoding="utf-8")


if __name__ == "__main__":
    main()
