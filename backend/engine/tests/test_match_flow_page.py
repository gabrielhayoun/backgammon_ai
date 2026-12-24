"""The match-flow page's state diagram and transition table come from the table."""

import pytest
from match_flow_page import PAGE, render_diagram, render_page, render_table

from backgammon_engine.match.transitions import TRANSITIONS

UPDATE = "uv run python backend/engine/tests/match_flow_page.py"


def test_the_page_shows_the_diagram_and_the_table_generated_from_the_rules() -> None:
    page = PAGE.read_text(encoding="utf-8")

    assert render_diagram() in page, f"the diagram is out of date: run `{UPDATE}`"
    assert render_table() in page, f"the table is out of date: run `{UPDATE}`"
    assert render_page(page) == page, f"the page is out of date: run `{UPDATE}`"


def test_the_table_has_one_line_per_transition() -> None:
    lines = render_table().splitlines()

    assert len(lines) == 2 + len(TRANSITIONS)
    assert lines[2] == (
        "| no match yet | `create_match` | `MatchCreated` | `GAME_OVER` |"
    )
    assert lines[3] == (
        "| `GAME_OVER` | `start_game` (a tie) | `OpeningRolled` | `GAME_OVER` |"
    )


def test_the_diagram_is_a_mermaid_block() -> None:
    diagram = render_diagram().splitlines()

    assert diagram[:2] == ["```mermaid", "stateDiagram-v2"]
    assert diagram[-1] == "```"


def test_a_page_without_its_generated_parts_is_refused() -> None:
    with pytest.raises(ValueError, match="state diagram"):
        render_page("# A page with neither the diagram nor the table\n")
