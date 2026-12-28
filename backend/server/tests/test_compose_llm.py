"""The Compose files and the paid models' variables (spec BG-84, S006).

Docker is not needed: the files are parsed. The app of the stack gets the settings of
both providers as text, the keys are never written in a file, and the browser suites'
stack pins ChatGPT's key empty so that a key on the host cannot reach them.
"""

from pathlib import Path
from typing import Final

import yaml  # type: ignore[import-untyped]

from backgammon_server.infrastructure.settings import Settings

ROOT: Final = Path(__file__).resolve().parents[3]
COMPOSE: Final = ROOT / "compose.yaml"
COMPOSE_E2E: Final = ROOT / "compose.e2e.yaml"
DOCKERFILE: Final = ROOT / "Dockerfile"

OPENAI_VARIABLES: Final = (
    "BG_OPENAI_API_KEY",
    "BG_OPENAI_KILL_SWITCH",
    "BG_OPENAI_DIFFICULTY",
)


def app_environment(path: Path) -> dict[str, str]:
    """Return the environment of the ``app`` service of a Compose file."""
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    environment = loaded["services"]["app"]["environment"]
    assert isinstance(environment, dict)
    return {str(name): str(value) for name, value in environment.items()}


def test_the_app_gets_chatgpt_s_key_switch_and_difficulty_as_text_only() -> None:
    environment = app_environment(COMPOSE)

    for name in OPENAI_VARIABLES:
        assert environment[name] == "${" + name + ":-}"  # the host's value or empty


def test_claude_s_variables_are_still_passed_beside_chatgpt_s() -> None:
    environment = app_environment(COMPOSE)

    for name in (
        "BG_ANTHROPIC_API_KEY",
        "BG_CLAUDE_KILL_SWITCH",
        "BG_CLAUDE_DIFFICULTY",
        "BG_LLM_DAILY_BUDGET_USD",
    ):
        assert environment[name] == "${" + name + ":-}"


def test_a_variable_the_app_is_given_is_a_setting_or_a_key_the_server_reads() -> None:
    fields = {f"BG_{name.upper()}" for name in Settings.model_fields}
    keys = {"BG_ANTHROPIC_API_KEY", "BG_OPENAI_API_KEY"}

    for name in OPENAI_VARIABLES:
        assert name in fields | keys


def test_the_browser_suites_never_see_a_key_from_the_host() -> None:
    # The file has Compose's own tags, which a YAML loader refuses: read its lines.
    lines = {line.strip() for line in COMPOSE_E2E.read_text("utf-8").splitlines()}

    assert 'BG_OPENAI_API_KEY: ""' in lines
    assert "BG_ANTHROPIC_API_KEY: fake-key-for-the-e2e-stack" in lines


def test_no_file_holds_a_key() -> None:
    for path in (COMPOSE, COMPOSE_E2E):
        text = path.read_text(encoding="utf-8")
        assert "sk-" not in text.replace("fake-key", "")


def test_the_image_installs_the_llm_extra_which_holds_the_openai_sdk() -> None:
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    ai = (ROOT / "backend" / "ai" / "pyproject.toml").read_text(encoding="utf-8")
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")

    syncs = [line for line in dockerfile.splitlines() if "uv sync --frozen" in line]
    assert len(syncs) == 2  # the release's environment and the development one
    assert all("--extra llm" in line for line in syncs)
    assert '"openai>=' in ai.split("[project.optional-dependencies]")[1]
    assert 'name = "openai"' in lock
