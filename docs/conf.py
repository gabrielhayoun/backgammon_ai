"""Sphinx configuration for the Backgammon AI documentation site.

The knowledge base in ``.knowledge/`` is the single source of every narrative page: the
architecture overview and the ADRs, and the chapters on getting started, the game
domain, the wire protocol, the AI players, the frontend and operations.
:func:`mirror_knowledge` copies them into ``docs/knowledge/`` (git-ignored) on every
build, with a chapter index generated from each chapter's ``index.md``. The API
reference is generated from the reStructuredText docstrings of every Python package by
sphinx-autoapi. ``make docs`` builds the site with warnings as errors (ADR-015).
"""

import re
import shutil
from pathlib import Path

from sphinx.application import Sphinx

DOCS_DIR = Path(__file__).resolve().parent
REPO_ROOT = DOCS_DIR.parent
KNOWLEDGE_DIR = REPO_ROOT / ".knowledge"
GENERATED_DIR = DOCS_DIR / "knowledge"

# Each mirrored section: (source folder, target folder name, page title, introduction).
# The order is the order of the site's navigation (see index.md).
MIRRORED_SECTIONS = (
    (
        KNOWLEDGE_DIR / "00-getting-started",
        "getting-started",
        "Getting started",
        "Setting up a machine, a tour of the repository and the daily workflow.",
    ),
    (
        KNOWLEDGE_DIR / "artifacts" / "architecture",
        "architecture",
        "Architecture",
        "The system overview, then every architecture decision record (ADR).",
    ),
    (
        KNOWLEDGE_DIR / "01-game-domain",
        "game-domain",
        "Game domain",
        "The rules engine: its vocabulary, its move rules and its match flow.",
    ),
    (
        KNOWLEDGE_DIR / "03-ai",
        "ai",
        "AI players",
        "The bots, from the random bot to a TD-Gammon network and Claude, and how "
        "they are measured in the arena and reached through the MCP server.",
    ),
    (
        KNOWLEDGE_DIR / "04-frontend",
        "frontend",
        "Frontend",
        "The browser client: the board, themes, move input, the session layer and "
        "accessibility.",
    ),
    (
        KNOWLEDGE_DIR / "02-protocol",
        "protocol",
        "Wire protocol",
        "The messages and REST bodies that the server and its clients exchange, and "
        "the Bot API.",
    ),
    (
        KNOWLEDGE_DIR / "05-operations",
        "operations",
        "Operations",
        "How to run the platform, its settings, the operator's guide, the logs, the "
        "metrics and deployment.",
    ),
)
SKIPPED_PAGES = frozenset({"index.md", "README.md"})
INDEX_ENTRY = re.compile(r"^## (?P<file>\S+\.md) - ")


def _page_order(page: Path) -> tuple[bool, str]:
    """Sort overview pages first, then ADRs and numbered pages by name."""
    return (page.name.startswith("ADR-"), page.name)


def _page_title(page: Path) -> str:
    """Return the page's first-level heading, or its file name without it."""
    for line in page.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return page.stem


def _descriptions(chapter: Path) -> dict[str, str]:
    """Read the line under each entry of the chapter's ``index.md``, by page name."""
    index = chapter / "index.md"
    if not index.is_file():
        return {}
    descriptions: dict[str, str] = {}
    current: str | None = None
    for line in index.read_text(encoding="utf-8").splitlines():
        entry = INDEX_ENTRY.match(line)
        if entry:
            current = entry["file"]
            descriptions[current] = ""
        elif current and line.strip() and not line.startswith("#"):
            descriptions[current] = f"{descriptions[current]} {line.strip()}".strip()
    return descriptions


def _chapter_index(title: str, intro: str, pages: list[Path], chapter: Path) -> str:
    """Write a chapter's page: its pages with their descriptions, and a hidden toctree.

    The toctree puts the pages in the sidebar and the navigation; the visible list
    carries what the chapter's ``index.md`` says about each one.
    """
    descriptions = _descriptions(chapter)
    entries = "\n\n".join(
        f"{{doc}}`{_page_title(page)} <{page.stem}>`"
        + (f"\n: {descriptions[page.name]}" if descriptions.get(page.name) else "")
        for page in pages
    )
    stems = "\n".join(page.stem for page in pages)
    return (
        f"# {title}\n\n{intro}\n\n{entries}\n\n"
        f"```{{toctree}}\n:hidden:\n:maxdepth: 1\n\n{stems}\n```\n"
    )


def mirror_knowledge() -> None:
    """Copy the knowledge-base pages into the docs tree and write chapter indexes."""
    if GENERATED_DIR.exists():
        shutil.rmtree(GENERATED_DIR)
    for source, target_name, title, intro in MIRRORED_SECTIONS:
        target = GENERATED_DIR / target_name
        target.mkdir(parents=True)
        pages = sorted(
            (p for p in source.glob("*.md") if p.name not in SKIPPED_PAGES),
            key=_page_order,
        )
        for page in pages:
            shutil.copy2(page, target / page.name)
        body = (
            _chapter_index(title, intro, pages, source)
            if pages
            else f"# {title}\n\nNothing here yet.\n"
        )
        (target / "index.md").write_text(body, encoding="utf-8")


mirror_knowledge()

# -- Project -------------------------------------------------------------------------
project = "Backgammon AI"
author = "Gabriel Hayoun"
copyright = "2026, Gabriel Hayoun"

# -- General -------------------------------------------------------------------------
extensions = [
    "myst_parser",
    "autoapi.extension",
    "sphinxcontrib.mermaid",
    "sphinx_copybutton",
]
source_suffix = {".md": "markdown", ".rst": "restructuredtext"}
exclude_patterns = ["_build", "standards"]
myst_enable_extensions = ["colon_fence", "deflist"]
myst_fence_as_directive = ["mermaid"]  # ```mermaid fences render on GitHub and here
myst_heading_anchors = 3

# -- API reference (sphinx-autoapi) --------------------------------------------------
autoapi_type = "python"
autoapi_dirs = [
    str(REPO_ROOT / "backend" / "engine" / "src"),
    str(REPO_ROOT / "backend" / "ai" / "src"),
    str(REPO_ROOT / "backend" / "protocol" / "src"),
    str(REPO_ROOT / "backend" / "server" / "src"),
    str(REPO_ROOT / "backend" / "training" / "src"),
    str(REPO_ROOT / "sdk" / "python" / "src"),
    str(REPO_ROOT / "sdk" / "mcp" / "src"),
]
autoapi_root = "reference"
autoapi_add_toctree_entry = False  # index.md lists it under its own "Reference" caption
autoapi_options = [
    "members",
    "undoc-members",
    "show-inheritance",
    "show-module-summary",
]
autoapi_python_class_content = "both"

# -- Link check (never part of CI: external sites flake) ----------------------------
# ``sphinx-build -b linkcheck docs docs/_build/linkcheck`` checks the external links by
# hand. The examples' own addresses are not on the internet.
linkcheck_ignore = [r"https?://(localhost|127\.0\.0\.1)(:\d+)?"]
linkcheck_timeout = 20
linkcheck_retries = 2

# -- HTML ----------------------------------------------------------------------------
html_theme = "furo"
html_title = "Backgammon AI"
# No "edit/view source" buttons: most pages are mirrored from .knowledge/, so links
# into docs/ would point at git-ignored copies. The index page links the repository.


# -- API reference: the protocol's discriminators -----------------------------------
# Every wire model of backgammon_protocol has a ``type`` field, the constant tag of its
# union. Listed as attributes, they would all be targets for the builtin ``type`` that
# annotations such as ``type[Command]`` mention, and Sphinx would find dozens. The
# "Wire protocol" chapter gives every model's tag, so the reference leaves them out.
def _skip_discriminators(
    _app: Sphinx, what: str, name: str, _obj: object, skip: bool, _options: object
) -> bool:
    """Skip the ``type`` attributes of the protocol's models in the API reference."""
    if what == "attribute" and name.startswith("backgammon_protocol."):
        return skip or name.endswith(".type")
    return skip


def setup(app: Sphinx) -> None:
    """Connect the handler that leaves the protocol's discriminators out."""
    app.connect("autoapi-skip-member", _skip_discriminators)
