"""The ``--env-file`` loader: ``BG_*`` variables from a dotenv file, never echoed."""

from pathlib import Path

import pytest

from backgammon_ai.arena.envfile import load_env_file
from backgammon_ai.errors import InvalidConfigurationError

FAKE_KEY = "sk-fake-not-a-real-key-0123456789"


def write(tmp_path: Path, text: str) -> Path:
    """Write a dotenv file and return its path."""
    path = tmp_path / "keys.env"
    path.write_text(text, encoding="utf-8")
    return path


def test_loads_bg_variables_and_reports_only_their_names(tmp_path: Path) -> None:
    path = write(tmp_path, f"BG_OPENAI_API_KEY={FAKE_KEY}\nBG_OPENAI_MODEL=gpt-x\n")
    environ: dict[str, str] = {}

    names = load_env_file(path, environ)

    assert names == ("BG_OPENAI_API_KEY", "BG_OPENAI_MODEL")
    assert environ == {"BG_OPENAI_API_KEY": FAKE_KEY, "BG_OPENAI_MODEL": "gpt-x"}


def test_reads_comments_blank_lines_export_quotes_and_spaces(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "# a comment\n\n"
        f'export BG_ANTHROPIC_API_KEY = "{FAKE_KEY}"\n'
        "BG_CLAUDE_MODEL='claude-x'  \n"
        "BG_CLAUDE_DIFFICULTY=hard # trailing comment\n"
        'BG_EMPTY=""\n',
    )
    environ: dict[str, str] = {}

    load_env_file(path, environ)

    assert environ == {
        "BG_ANTHROPIC_API_KEY": FAKE_KEY,
        "BG_CLAUDE_MODEL": "claude-x",
        "BG_CLAUDE_DIFFICULTY": "hard",
        "BG_EMPTY": "",
    }


def test_a_hash_inside_quotes_is_kept(tmp_path: Path) -> None:
    path = write(tmp_path, 'BG_NOTE="a # b"\n')
    environ: dict[str, str] = {}

    load_env_file(path, environ)

    assert environ == {"BG_NOTE": "a # b"}


def test_ignores_variables_without_the_bg_prefix(tmp_path: Path) -> None:
    path = write(tmp_path, f"OPENAI_API_KEY={FAKE_KEY}\nPATH=/nowhere\n")
    environ: dict[str, str] = {}

    assert load_env_file(path, environ) == ()
    assert environ == {}


def test_a_variable_already_set_wins(tmp_path: Path) -> None:
    path = write(tmp_path, "BG_OPENAI_MODEL=from-file\nBG_CLAUDE_MODEL=from-file\n")
    environ = {"BG_OPENAI_MODEL": "from-shell"}

    names = load_env_file(path, environ)

    assert names == ("BG_CLAUDE_MODEL",)
    assert environ["BG_OPENAI_MODEL"] == "from-shell"


def test_a_missing_file_is_an_error_naming_the_path(tmp_path: Path) -> None:
    with pytest.raises(InvalidConfigurationError, match="cannot read") as error:
        load_env_file(tmp_path / "absent.env", {})

    assert "absent.env" in str(error.value)


@pytest.mark.parametrize(
    "line", ["BG_ONLY_A_NAME", "=value", "BG BAD=value", 'BG_OPEN="unterminated']
)
def test_a_malformed_line_is_refused_without_quoting_it(
    tmp_path: Path, line: str
) -> None:
    path = write(tmp_path, f"BG_OK=1\n{line}{FAKE_KEY}\n")

    with pytest.raises(InvalidConfigurationError, match="line 2") as error:
        load_env_file(path, {})

    assert FAKE_KEY not in str(error.value)
    assert line not in str(error.value)
