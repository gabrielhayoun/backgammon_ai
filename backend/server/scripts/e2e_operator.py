"""The operator's command line, for the browser suite to call (BG-72).

The acceptance specs act as the operator would: they turn the Claude kill switch on
(``backgammon-bots llm off``), read the day's spend (``llm status``), issue a bot token
and revoke it. Those are commands of the server's image, and the suite's runner is the
Playwright image, which has no Python and no database client. This script is the small
bridge between them: it runs in the app's image, on the same database, and runs the
operator's own ``backgammon-bots`` command for each request, returning what it printed.

It is a tool of the test stack and nothing else:

- ``compose.e2e.yaml`` starts it beside the app, on the app's own network, with no port
  published on the host; the native run starts it on ``127.0.0.1``;
- it runs only ``backgammon-bots``, and only the commands the specs need
  (:data:`COMMANDS`), never a shell and never another program;
- it is not part of the server, which still has no route that issues a token or flips
  the switch (BG-49, BG-65).

``POST /run`` takes ``{"args": ["llm", "off"]}`` and answers
``{"status": 0, "stdout": "...", "stderr": "..."}`` with the command's exit status and
output; ``GET /health`` answers 200. ``E2E_OPERATOR_PORT`` (8300 by default) and
``E2E_OPERATOR_HOST`` (``127.0.0.1``) say where it listens, and the command reads the
database from ``BG_DATABASE_URL``, as the operator's command does.
"""

import json
import os
import shutil
import subprocess
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Final, override

__all__ = ["COMMANDS", "main", "run_operator_command"]

PROGRAM: Final = "backgammon-bots"
"""The operator's command: the only program this bridge runs."""

COMMANDS: Final = frozenset({"create", "issue", "revoke", "list", "llm"})
"""The commands of ``backgammon-bots`` the specs use."""

MAX_BODY: Final = 4096
"""The most a request may weigh, in bytes: a command's arguments are a few words."""

TIMEOUT: Final = 60
"""Seconds a command may take."""


def run_operator_command(args: list[str]) -> dict[str, object]:
    """Run ``backgammon-bots`` with ``args`` and return its status and output.

    :param args: The command's arguments, such as ``["llm", "status"]``.
    :return: ``status`` (the exit status), ``stdout`` and ``stderr``.
    :raises ValueError: If ``args`` do not start with a command of :data:`COMMANDS`.
    """
    if not args or args[0] not in COMMANDS:
        msg = f"only these commands run: {', '.join(sorted(COMMANDS))}"
        raise ValueError(msg)
    program = shutil.which(PROGRAM)
    if program is None:
        msg = f"{PROGRAM} is not on the PATH"
        raise ValueError(msg)
    done = subprocess.run(  # noqa: S603 - a fixed program, with arguments from a list
        [program, *args],
        capture_output=True,
        text=True,
        timeout=TIMEOUT,
        check=False,
    )
    return {"status": done.returncode, "stdout": done.stdout, "stderr": done.stderr}


class _Handler(BaseHTTPRequestHandler):
    """Answers ``GET /health`` and ``POST /run``."""

    @override
    def log_message(self, format: str, *args: object) -> None:
        """Keep the log quiet: the suite's own report says what ran."""

    def _send(self, status: HTTPStatus, body: dict[str, object]) -> None:
        """Answer with a JSON body."""
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:
        """Answer the health check."""
        if self.path == "/health":
            self._send(HTTPStatus.OK, {"status": "ok"})
        else:
            self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_POST(self) -> None:
        """Run a command of the operator's."""
        if self.path != "/run":
            self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        if length > MAX_BODY:
            self._send(HTTPStatus.CONTENT_TOO_LARGE, {"error": "the body is too large"})
            return
        try:
            body: object = json.loads(self.rfile.read(length) or b"{}")
            args = body.get("args") if isinstance(body, dict) else None
            if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
                msg = "args is a list of strings"
                raise ValueError(msg)
            self._send(HTTPStatus.OK, run_operator_command(list(args)))
        except (ValueError, subprocess.TimeoutExpired) as error:
            self._send(HTTPStatus.UNPROCESSABLE_CONTENT, {"error": str(error)})


def main() -> int:
    """Serve until interrupted.

    :return: The exit status: 0 after an interrupt.
    """
    host = os.environ.get("E2E_OPERATOR_HOST", "127.0.0.1")
    port = int(os.environ.get("E2E_OPERATOR_PORT", "8300"))
    server = ThreadingHTTPServer((host, port), _Handler)
    print(f"The operator's bridge answers on http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
