"""The process pool that runs policies away from the event loop (ADR-012).

Policies are pure Python and bound by the CPU, so a policy thinking on the server's
event loop would stall every match, and threads would not help under the global
interpreter lock. :class:`PolicyPool` runs them in worker processes instead. The
server's composition root creates one pool and shares it with every
:class:`~backgammon_ai.policy_agent.PolicyAgent`.

A decision is :func:`~backgammon_ai.policy.policy_decision` run in a worker on a
pickled copy of the policy and the request, awaited under a deadline. When the pool
cannot bring the decision back, it raises a
:class:`~backgammon_ai.errors.PolicyPoolError`, which an agent answers with its
fallback, and it heals itself:

- a worker that died leaves the executor broken for good, so the pool switches to a
  new one;
- a decision that missed its deadline after it started keeps its worker busy,
  perhaps forever, so the pool switches to a new executor as well;
- in both cases the old executor is stopped at once, its workers killed, so a stuck
  policy can never hold capacity or hang shutdown. Decisions still running on it fail
  and fall back.

A decision that missed its deadline while still queued is simply dropped.

A pool may run a function in each worker as it starts (``initializer``): the server's
TD seats load the champion there, once per worker, so that no decision carries or reads
it (spec BG-63, Q004). Every replacement executor's workers run it too.
"""

import asyncio
import logging
import multiprocessing
import os
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass
from types import TracebackType
from typing import Final, Self

from backgammon_ai.decisions import Decision, DecisionRequest
from backgammon_ai.errors import (
    DeadlineExceededError,
    InvalidConfigurationError,
    PolicyFailedError,
    PolicyPoolError,
    PoolClosedError,
    WorkerLostError,
)
from backgammon_ai.policy import Policy, policy_decision

__all__ = ["PolicyPool", "PoolLoad"]

_START_METHOD: Final = "spawn"
"""Workers start from a fresh interpreter, the same way on every platform."""

_LOGGER: Final = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class PoolLoad:
    """How loaded a pool is at one moment.

    :param workers: How many worker processes the pool runs decisions in.
    :param busy: How many of them run a decision.
    :param queued: How many decisions wait for a worker.
    """

    workers: int
    busy: int
    queued: int


class PolicyPool:
    """Worker processes that run policies, within a deadline, and heal after failures.

    Workers are spawned, not forked: each starts from a fresh interpreter, which is
    the same on every platform and safe in a process that runs threads. They start on
    first use, so the first decision on a fresh executor also pays for a worker's
    start-up.

    Use the pool from the thread that runs the event loop, and close it when the
    loop's work is done, directly or as a context manager. Stopping a failed
    executor takes a few milliseconds on the event loop, and only after a failure.

    :param workers: How many worker processes run decisions at the same time; by
        default, as many as the processors this process may use.
    :param initializer: A function that every worker runs once, as it starts, before
        its first decision; it must be picklable, and it runs in a fresh interpreter. A
        worker whose initializer raises breaks its executor, which the pool replaces
        like a worker that died, so an initializer must not raise.
    :raises InvalidConfigurationError: If ``workers`` is below 1.
    """

    __slots__ = (
        "_closed",
        "_context",
        "_executor",
        "_in_flight",
        "_initializer",
        "workers",
    )

    def __init__(
        self,
        workers: int | None = None,
        *,
        initializer: Callable[[], object] | None = None,
    ) -> None:
        """Prepare the executor; no worker starts until the first decision."""
        if workers is not None and workers < 1:
            msg = f"a pool needs at least one worker, not {workers}"
            raise InvalidConfigurationError(msg)
        self.workers = workers
        self._initializer = initializer
        self._context = multiprocessing.get_context(_START_METHOD)
        self._executor = self._new_executor()
        self._closed = False
        self._in_flight = 0

    def load(self) -> PoolLoad:
        """Return how many workers there are, how many run a decision, how many wait.

        A decision is in flight from the moment :meth:`decide` takes it until it is
        answered, fails or is dropped; the workers run as many as there are of them
        and the others wait in the executor's queue. It is the pool's own count, read
        without a lock, for the server's metrics (BG-74).
        """
        workers = self.workers if self.workers is not None else _processors()
        busy = min(self._in_flight, workers)
        return PoolLoad(workers=workers, busy=busy, queued=self._in_flight - busy)

    async def decide(
        self, policy: Policy, request: DecisionRequest, *, deadline: float
    ) -> Decision:
        """Return the decision ``policy`` makes for ``request``, made in a worker.

        :param policy: The policy that decides; it is pickled for the worker.
        :param request: The decision to make.
        :param deadline: How many seconds the decision may take, start-up included.
        :return: The policy's decision, which ``request`` allows.
        :raises DeadlineExceededError: If the deadline passes first.
        :raises WorkerLostError: If a worker died, or was stopped, before answering.
        :raises PolicyFailedError: If the policy raised, gave an answer the request
            does not allow, or could not be pickled.
        :raises PoolClosedError: If the pool is closed.
        """
        if self._closed:
            msg = "the pool is closed: it runs no more decisions"
            raise PoolClosedError(msg)
        executor = self._executor
        self._in_flight += 1
        try:
            return await self._run(executor, policy, request, deadline)
        except PolicyPoolError:
            raise
        except BrokenProcessPool as error:
            self._replace(executor, "a worker process died")
            msg = "a worker process died, or was stopped, before it could answer"
            raise WorkerLostError(msg) from error
        except Exception as error:  # the policy's own failure: the pool runs any code
            msg = f"the policy failed in its worker: {error!r}"
            raise PolicyFailedError(msg) from error
        finally:
            self._in_flight -= 1

    def close(self) -> None:
        """Stop every worker: the pool runs no more decisions.

        Decisions still running fail and fall back. Closing again does nothing.
        """
        if self._closed:
            return
        self._closed = True
        _stop(self._executor)

    def __enter__(self) -> Self:
        """Return the pool, which :meth:`__exit__` closes."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the pool."""
        self.close()

    async def _run(
        self,
        executor: ProcessPoolExecutor,
        policy: Policy,
        request: DecisionRequest,
        deadline: float,
    ) -> Decision:
        """Submit the decision to ``executor`` and await it within ``deadline``.

        The pool submits and wraps the future itself, as ``loop.run_in_executor``
        does, so that it can tell, once the deadline has passed, whether the decision
        ever reached a worker.
        """
        future = executor.submit(policy_decision, policy, request)
        try:
            return await asyncio.wait_for(asyncio.wrap_future(future), deadline)
        except TimeoutError as error:
            if future.done() and not future.cancelled():
                raise  # the policy's own TimeoutError: it is not the deadline
            if not future.cancel():
                # The decision runs in a worker, which it may hold for good.
                self._replace(executor, "a decision missed its deadline in a worker")
            msg = f"the policy did not decide within its deadline of {deadline} s"
            raise DeadlineExceededError(msg) from error

    def _replace(self, failed: ProcessPoolExecutor, reason: str) -> None:
        """Switch to a new executor if ``failed`` is the current one, and stop it."""
        if failed is self._executor and not self._closed:
            _LOGGER.warning("%s: the policy pool starts a new executor", reason)
            self._executor = self._new_executor()
        _stop(failed)

    def _new_executor(self) -> ProcessPoolExecutor:
        """Return an executor with the pool's size and start method."""
        return ProcessPoolExecutor(
            max_workers=self.workers,
            mp_context=self._context,
            initializer=self._initializer,
        )


def _processors() -> int:
    """Return the processors this process may use: an executor's default size."""
    return os.process_cpu_count() or 1


def _stop(executor: ProcessPoolExecutor) -> None:
    """Stop ``executor`` at once: kill its workers, then shut it down.

    Killing comes first: the executor's manager thread then sees a broken pool, fails
    every decision still running or queued with ``BrokenProcessPool``, and joins the
    dead workers, which lets ``shutdown`` return within milliseconds. Shutting down
    first with ``cancel_futures=True`` would cancel other agents' queued decisions,
    which they would take for their own cancellation.

    Python 3.13's executor has no public way to reach its workers, so this reads its
    ``_processes``, as Python 3.14's ``terminate_workers()`` does. Stopping an
    executor twice does nothing more.
    """
    # Private, as explained above; None once the executor has been shut down.
    workers = list((executor._processes or {}).values())
    for worker in workers:
        worker.kill()
    executor.shutdown(wait=True)
