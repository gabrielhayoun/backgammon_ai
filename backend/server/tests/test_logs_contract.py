"""The log vocabulary, its page and the code agree (spec BG-73, I003).

The events and fields are a contract with whoever reads the logs and, from BG-74, with
the dashboards and alert rules. These tests read the server's own source and the
operator's page, so that none of the three can change without the others.
"""

import ast
import re
from pathlib import Path
from typing import Final

import pytest

from backgammon_server.application.logs import EVENT_NAMES, FIELD_NAMES

SOURCE: Final = Path(__file__).resolve().parents[1] / "src" / "backgammon_server"
PAGE: Final = (
    Path(__file__).resolve().parents[3]
    / ".knowledge"
    / "00-getting-started"
    / "04-reading-the-logs.md"
)
LEVELS: Final = frozenset(
    {"debug", "info", "warning", "error", "exception", "critical"}
)
IDS: Final = ("request_id", "connection_id", "match_id", "command_id")


def sources() -> list[Path]:
    """Every module of the server."""
    return sorted(SOURCE.rglob("*.py"))


def logging_calls() -> list[tuple[Path, ast.Call]]:
    """Every call of ``_LOGGER``'s level methods, and of ``log``, in the server."""
    found: list[tuple[Path, ast.Call]] = []
    for path in sources():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "_LOGGER"
                and (node.func.attr in LEVELS or node.func.attr == "log")
            ):
                found.append((path, node))
    return found


def test_the_server_logs_through_its_loggers_and_finds_them() -> None:
    assert len(logging_calls()) > 40


def test_every_logging_call_of_the_server_says_its_event() -> None:
    bare = [
        f"{path.relative_to(SOURCE)}:{call.lineno}"
        for path, call in logging_calls()
        if "extra" not in {keyword.arg for keyword in call.keywords}
    ]

    assert bare == []


def test_every_declared_event_is_used_by_the_code_and_the_other_way_round() -> None:
    used: set[str] = set()
    for path in sources():
        if path.name == "logs.py" and path.parent.name == "application":
            continue
        used.update(re.findall(r'event\(\s*"([a-z_.]+)"', path.read_text("utf-8")))

    assert used == EVENT_NAMES


@pytest.fixture(scope="module")
def page() -> str:
    """The operator's page."""
    return PAGE.read_text(encoding="utf-8")


@pytest.mark.parametrize("name", sorted(EVENT_NAMES))
def test_the_operators_page_documents_every_event(name: str, page: str) -> None:
    assert f"`{name}`" in page


@pytest.mark.parametrize("name", [*sorted(FIELD_NAMES), *IDS])
def test_the_operators_page_documents_every_field_and_id(name: str, page: str) -> None:
    assert f"`{name}`" in page


def test_the_operators_page_names_no_event_the_code_lacks(page: str) -> None:
    areas = {name.split(".")[0] for name in EVENT_NAMES}
    named = set(re.findall(r"`([a-z]+\.[a-z_]+)`", page))

    assert {name for name in named if name.split(".")[0] in areas} <= EVENT_NAMES


def test_the_page_is_in_the_chapter_index() -> None:
    index = (PAGE.parent / "index.md").read_text(encoding="utf-8")

    assert "## 04-reading-the-logs.md - Reading the Logs" in index
