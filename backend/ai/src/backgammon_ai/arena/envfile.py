r"""``--env-file``: the ``BG_*`` variables of a dotenv file, loaded without a trace.

The arena's LLM bots read their keys from the process environment, and an operator
keeps them in a git-ignored dotenv file. :func:`load_env_file` copies the file's
``BG_*`` variables into an environment, and nothing else:

- a line is ``NAME=VALUE`` or ``export NAME=VALUE``; spaces around the name and the
  value are ignored, and a value may be in single or double quotes, in which a ``#``
  is text; an unquoted value ends at `` #``;
- blank lines and lines that start with ``#`` are comments;
- a variable that does not start with ``BG_`` is ignored, so a file shared with other
  tools never leaks into the run;
- a variable already set wins over the file, as with any dotenv loader, so the shell
  can override a file.

It returns the names it set and never a value, and its errors name the file and the
line number, never the line, since a key may be on it (N003).

>>> environ = {}
>>> import tempfile, pathlib
>>> with tempfile.TemporaryDirectory() as folder:
...     path = pathlib.Path(folder, "keys.env")
...     _ = path.write_text("BG_OPENAI_MODEL=gpt-x\nOTHER=1\n", encoding="utf-8")
...     load_env_file(path, environ)
('BG_OPENAI_MODEL',)
>>> environ
{'BG_OPENAI_MODEL': 'gpt-x'}
"""

import re
from collections.abc import MutableMapping
from pathlib import Path
from typing import Final

from backgammon_ai.errors import InvalidConfigurationError

__all__ = ["PREFIX", "load_env_file"]

PREFIX: Final = "BG_"
"""The variables that are loaded: those of the platform's own settings."""

_LINE: Final = re.compile(
    r"""
    \s*(?:export\s+)?        # an optional export
    (?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*
    (?:
        "(?P<double>[^"]*)"
      | '(?P<single>[^']*)'
      | (?P<bare>(?!["'])[^#\s]*)
    )
    \s*(?:\#.*)?$            # a trailing comment
    """,
    re.VERBOSE,
)
"""One assignment: a name, an equals sign, and a quoted or bare value."""


def load_env_file(
    path: Path | str, environ: MutableMapping[str, str]
) -> tuple[str, ...]:
    """Copy the ``BG_*`` variables of a dotenv file into ``environ``.

    :param path: The dotenv file.
    :param environ: The environment to fill, such as :data:`os.environ`.
    :return: The names set, in file order: the variables of the file that start with
        ``BG_`` and were not already in ``environ``. Never a value.
    :raises InvalidConfigurationError: If the file cannot be read, or a line is
        neither a comment, blank nor an assignment; the message names the file and
        the line's number, never its text.
    """
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        msg = f"cannot read the environment file {path}: {type(error).__name__}"
        raise InvalidConfigurationError(msg) from error
    loaded: list[str] = []
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = _LINE.fullmatch(line)
        if match is None:
            msg = f"line {number} of {path} is not NAME=VALUE (its text is not shown)"
            raise InvalidConfigurationError(msg)
        name = match["name"]
        if not name.startswith(PREFIX) or name in environ:
            continue
        groups = (match["double"], match["single"], match["bare"])
        environ[name] = next(value for value in groups if value is not None)
        loaded.append(name)
    return tuple(loaded)
