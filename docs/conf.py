"""Sphinx configuration for the Backgammon AI documentation site.

The knowledge base in ``.knowledge/`` is the single source for the architecture
overview, the ADRs, the getting-started chapter and the game-domain chapter:
:func:`mirror_knowledge` copies those pages into ``docs/knowledge/`` (git-ignored) on
every build. The API reference is generated from the reStructuredText docstrings by
sphinx-autoapi.
"""

import shutil
from pathlib import Path

from sphinx.application import Sphinx

DOCS_DIR = Path(__file__).resolve().parent
REPO_ROOT = DOCS_DIR.parent
KNOWLEDGE_DIR = REPO_ROOT / ".knowledge"
GENERATED_DIR = DOCS_DIR / "knowledge"

# Each mirrored section: (source folder, target folder name, page title).
MIRRORED_SECTIONS = (
    (KNOWLEDGE_DIR / "00-getting-started", "getting-started", "Getting started"),
    (KNOWLEDGE_DIR / "01-game-domain", "game-domain", "Game domain"),
    (KNOWLEDGE_DIR / "artifacts" / "architecture", "architecture", "Architecture"),
    (KNOWLEDGE_DIR / "02-protocol", "protocol", "Wire protocol"),
    (KNOWLEDGE_DIR / "03-ai", "ai", "AI players"),
)
SKIPPED_PAGES = frozenset({"index.md", "README.md"})


def _page_order(page: Path) -> tuple[bool, str]:
    """Sort overview pages first, then ADRs and numbered pages by name."""
    return (page.name.startswith("ADR-"), page.name)


def mirror_knowledge() -> None:
    """Copy the knowledge-base pages into the docs tree and write a toctree index."""
    if GENERATED_DIR.exists():
        shutil.rmtree(GENERATED_DIR)
    for source, target_name, title in MIRRORED_SECTIONS:
        target = GENERATED_DIR / target_name
        target.mkdir(parents=True)
        pages = sorted(
            (p for p in source.glob("*.md") if p.name not in SKIPPED_PAGES),
            key=_page_order,
        )
        for page in pages:
            shutil.copy2(page, target / page.name)
        entries = "\n".join(page.stem for page in pages)
        body = (
            f"```{{toctree}}\n:maxdepth: 1\n\n{entries}\n```\n"
            if pages
            else "Nothing here yet.\n"
        )
        (target / "index.md").write_text(f"# {title}\n\n{body}", encoding="utf-8")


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
