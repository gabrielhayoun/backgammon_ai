"""Start the real server as a process of its own, and read what it costs (BG-75).

The benchmark measures the server's memory, so the server runs as a process that the
benchmark does not share: :func:`serving` starts ``bench_serve.py`` (the composition
root's application, with seeded dice, served by uvicorn on a loopback port), waits until
``GET /api/v1/health`` answers, and stops it when the block ends: the benchmark closes
the server's standard input, which ends it, and the server shuts itself down (its
sessions, then its pool's workers, then its database). Nothing is ever killed: a server
that does not stop in time is asked to terminate, and an error says so.

:func:`footprint_of` adds up the resident memory of the server and of the worker
processes of its pools, from the process table that ``ps`` prints (the same command on
macOS and on Linux), so no package is needed. A figure is the resident set, in KiB.
"""

import asyncio
import os
import secrets
import sys
import tempfile
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import httpx2

from bench_errors import BenchmarkError

__all__ = [
    "HOST",
    "BenchServer",
    "Footprint",
    "footprint_of",
    "parse_cpu_time",
    "parse_process_table",
    "serving",
]

HOST: Final = "127.0.0.1"
"""The server listens on loopback only."""

START_TIMEOUT: Final = 90.0
"""Seconds the server has to answer its health check after it starts."""

STOP_TIMEOUT: Final = 60.0
"""Seconds the server has to stop once its standard input is closed."""

_SERVE_SCRIPT: Final = Path(__file__).with_name("bench_serve.py")
_KIB_PER_MIB: Final = 1024
_LOG_TAIL: Final = 2000


@dataclass(frozen=True, slots=True)
class Footprint:
    """The resident memory of the server and of its pools' workers, in KiB.

    :param server_kib: The server process.
    :param workers_kib: Every worker process below it, together.
    :param workers: How many worker processes run.
    """

    server_kib: int
    workers_kib: int
    workers: int

    @property
    def total_kib(self) -> int:
        """The server and its workers together."""
        return self.server_kib + self.workers_kib

    @property
    def server_mib(self) -> float:
        """The server process alone, in MiB."""
        return self.server_kib / _KIB_PER_MIB

    @property
    def workers_mib(self) -> float:
        """The workers together, in MiB."""
        return self.workers_kib / _KIB_PER_MIB

    @property
    def total_mib(self) -> float:
        """The whole server, in MiB."""
        return self.total_kib / _KIB_PER_MIB


def parse_process_table(text: str) -> dict[int, tuple[int, int]]:
    """Read the output of ``ps -A -o pid=,ppid=,rss=``.

    :param text: One line per process: its id, its parent's id and its resident KiB.
    :return: The parent and the resident KiB of each process, by process id; a line
        that is not three whole numbers is skipped.
    """
    table: dict[int, tuple[int, int]] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 3 and all(part.isdigit() for part in parts):  # noqa: PLR2004
            table[int(parts[0])] = (int(parts[1]), int(parts[2]))
    return table


def parse_cpu_time(text: str) -> float:
    """Read the CPU time ``ps -o time=`` prints, in seconds.

    The format is ``[[days-]hours:]minutes:seconds``, the seconds with hundredths on
    macOS and whole on Linux.

    :raises BenchmarkError: If the text is none of these.

    >>> parse_cpu_time("1:02.50")
    62.5
    >>> parse_cpu_time("1-02:03:04")
    93784.0
    """
    clock = text.strip()
    days = 0
    if "-" in clock:
        day_text, clock = clock.split("-", 1)
        days = int(day_text) if day_text.isdigit() else -1
    try:
        parts = [float(part) for part in clock.split(":")]
    except ValueError:
        parts = []
    if days < 0 or not 2 <= len(parts) <= 3:  # noqa: PLR2004
        msg = f"{text.strip()!r} is not a CPU time"
        raise BenchmarkError(msg)
    seconds = 0.0
    for part in parts:
        seconds = seconds * 60 + part
    return days * 86400 + seconds


def footprint_of(pid: int, table: Mapping[int, tuple[int, int]]) -> Footprint:
    """Add up the memory of a process and of all its descendants.

    :param pid: The server's process id.
    :param table: The process table of :func:`parse_process_table`.
    :raises BenchmarkError: If the process is not in the table: it has died.
    """
    if pid not in table:
        msg = f"the server (process {pid}) is not running"
        raise BenchmarkError(msg)
    children: dict[int, list[int]] = {}
    for child, (parent, _) in table.items():
        children.setdefault(parent, []).append(child)
    below: list[int] = []
    queue = list(children.get(pid, []))
    while queue:
        current = queue.pop()
        below.append(current)
        queue.extend(children.get(current, []))
    return Footprint(
        server_kib=table[pid][1],
        workers_kib=sum(table[child][1] for child in below),
        workers=len(below),
    )


class BenchServer:
    """A running server: where to reach it, and what it costs.

    :param process: The server's process.
    :param port: The port it listens on.
    :param token: The bearer token its ``/metrics`` asks for.
    :param log: The file that holds what it writes, for a failure to explain itself.
    """

    def __init__(
        self,
        process: asyncio.subprocess.Process,
        *,
        port: int,
        token: str,
        log: Path,
    ) -> None:
        """Keep the process, its port, its token and its log."""
        self.process = process
        self.port = port
        self.token = token
        self.log = log

    @property
    def url(self) -> str:
        """The server's base URL."""
        return f"http://{HOST}:{self.port}"

    @property
    def origin(self) -> str:
        """The page origin the server admits: its own."""
        return self.url

    async def footprint(self) -> Footprint:
        """Read the server's resident memory and its workers' now."""
        ps = await asyncio.create_subprocess_exec(
            "ps",
            "-A",
            "-o",
            "pid=,ppid=,rss=",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        output, _ = await ps.communicate()
        return footprint_of(self.process.pid, parse_process_table(output.decode()))

    async def cpu_seconds(self) -> float:
        """Read the CPU time the server process has used so far, in seconds."""
        ps = await asyncio.create_subprocess_exec(
            "ps",
            "-o",
            "time=",
            "-p",
            str(self.process.pid),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        output, _ = await ps.communicate()
        return parse_cpu_time(output.decode())

    def log_tail(self) -> str:
        """Return the end of what the server wrote, to explain a failure."""
        text = self.log.read_text(encoding="utf-8", errors="replace")
        return text[-_LOG_TAIL:]


@asynccontextmanager
async def serving(
    *,
    port: int,
    seed: int,
    pool_workers: int,
    database_url: str | None = None,
) -> AsyncIterator[BenchServer]:
    """Run the server until the block ends.

    :param port: The loopback port to listen on.
    :param seed: The seed of the dice.
    :param pool_workers: ``BG_POOL_WORKERS``: the worker processes the bots think in.
    :param database_url: ``BG_DATABASE_URL``; the server keeps its data in memory
        without one.
    :raises BenchmarkError: If the server does not start, or does not stop.
    """
    token = secrets.token_hex(16)
    environment = {
        name: value for name, value in os.environ.items() if not name.startswith("BG_")
    }
    environment.update(
        {
            "BG_ENV": "production",
            "BG_ALLOWED_ORIGINS": f"http://{HOST}:{port}",
            "BG_METRICS_ENABLED": "true",
            "BG_METRICS_TOKEN": token,
            "BG_POOL_WORKERS": str(pool_workers),
            "BG_GUEST_SESSIONS_PER_HOUR": "1000000",
        }
    )
    if database_url is not None:
        environment["BG_DATABASE_URL"] = database_url
    with tempfile.TemporaryDirectory(prefix="bench-server-") as folder:
        log = Path(folder) / "server.log"
        with log.open("wb") as sink:
            process = await asyncio.create_subprocess_exec(
                sys.executable,
                str(_SERVE_SCRIPT),
                "--port",
                str(port),
                "--seed",
                str(seed),
                stdin=asyncio.subprocess.PIPE,
                stdout=sink,
                stderr=sink,
                env=environment,
            )
        server = BenchServer(process, port=port, token=token, log=log)
        try:
            await _await_health(server)
            yield server
        finally:
            await _stop(server)


async def _await_health(server: BenchServer) -> None:
    """Wait until the server answers its health check."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + START_TIMEOUT
    async with httpx2.AsyncClient(base_url=server.url, timeout=2.0) as client:
        while loop.time() < deadline:
            if server.process.returncode is not None:
                msg = f"the server stopped at start-up: {server.log_tail()}"
                raise BenchmarkError(msg)
            try:
                answer = await client.get("/api/v1/health")
            except httpx2.TransportError:
                answer = None
            if answer is not None and answer.status_code == httpx2.codes.OK:
                return
            await asyncio.sleep(0.1)
    msg = f"the server did not answer within {START_TIMEOUT:.0f} s: {server.log_tail()}"
    raise BenchmarkError(msg)


async def _stop(server: BenchServer) -> None:
    """End the server by closing its standard input, and wait for it."""
    process = server.process
    if process.returncode is not None:
        return
    if process.stdin is not None:
        process.stdin.close()
    try:
        await asyncio.wait_for(process.wait(), STOP_TIMEOUT)
    except TimeoutError:
        process.terminate()
        try:
            await asyncio.wait_for(process.wait(), STOP_TIMEOUT)
        except TimeoutError as error:
            msg = f"the server (process {process.pid}) does not stop"
            raise BenchmarkError(msg) from error
