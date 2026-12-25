"""Policies for the AI tests, importable by spawned worker processes.

A worker unpickles a policy by importing its class from its module, and spawned
workers inherit the parent's ``sys.path``. The root ``pyproject.toml`` puts this
folder on pytest's ``pythonpath``, so workers import these policies by name, which
they could not do for classes defined in a test module. Every policy here is
stateless and picklable, as the ``Policy`` contract requires (ADR-012).
"""

import os
import time
from typing import Final, override

from backgammon_ai.decisions import Action, DecisionRequest
from backgammon_ai.policy import CubeAction, DoubleResponse, Policy
from backgammon_engine import PlayId

CRASH_STATUS: Final = 13
"""The exit status of a worker that :class:`CrashingPolicy` kills."""


class PolicyBugError(Exception):
    """The error :class:`FailingPolicy` raises, as a buggy policy would."""


class ScriptedPolicy(Policy):
    """Answers the same way every time.

    :param play: The index of the play to choose; a negative index counts from the
        end, as in a list, so -1 is the last play.
    :param cube: The answer before rolling.
    :param response: The answer to a double.
    """

    __slots__ = ("cube", "play", "response")

    def __init__(
        self,
        *,
        play: int = 0,
        cube: CubeAction = Action.ROLL,
        response: DoubleResponse = Action.TAKE,
    ) -> None:
        """Keep the scripted answers."""
        self.play = play
        self.cube = cube
        self.response = response

    @override
    def choose_play(self, request: DecisionRequest) -> PlayId:
        """Return the scripted index, counted from the end when negative."""
        return PlayId(self.play if self.play >= 0 else len(request.plays) + self.play)

    @override
    def cube_action(self, request: DecisionRequest) -> CubeAction:
        """Return the scripted answer."""
        return self.cube

    @override
    def respond_double(self, request: DecisionRequest) -> DoubleResponse:
        """Return the scripted answer."""
        return self.response


class SlowPolicy(Policy):
    """Thinks for ``delay`` seconds, then lets ``then`` decide.

    :param delay: How long to sleep before every answer.
    :param then: The policy that answers.
    """

    __slots__ = ("delay", "then")

    def __init__(self, delay: float, then: Policy) -> None:
        """Keep the delay and the policy that answers."""
        self.delay = delay
        self.then = then

    @override
    def choose_play(self, request: DecisionRequest) -> PlayId:
        """Think, then let the other policy choose."""
        self._think()
        return self.then.choose_play(request)

    @override
    def cube_action(self, request: DecisionRequest) -> CubeAction:
        """Think, then let the other policy decide."""
        self._think()
        return self.then.cube_action(request)

    @override
    def respond_double(self, request: DecisionRequest) -> DoubleResponse:
        """Think, then let the other policy answer."""
        self._think()
        return self.then.respond_double(request)

    def _think(self) -> None:
        """Sleep: a stand-in for a long computation."""
        time.sleep(self.delay)


class CrashingPolicy(Policy):
    """Kills the process that runs it, at once, as a crash would."""

    __slots__ = ()

    @override
    def choose_play(self, request: DecisionRequest) -> PlayId:
        """End the process."""
        os._exit(CRASH_STATUS)

    @override
    def cube_action(self, request: DecisionRequest) -> CubeAction:
        """End the process."""
        os._exit(CRASH_STATUS)

    @override
    def respond_double(self, request: DecisionRequest) -> DoubleResponse:
        """End the process."""
        os._exit(CRASH_STATUS)


class FailingPolicy(Policy):
    """Raises whenever it is asked anything.

    :param error: The kind of exception to raise; :class:`PolicyBugError` by default.
    """

    __slots__ = ("error",)

    def __init__(self, error: type[Exception] = PolicyBugError) -> None:
        """Keep the kind of exception to raise."""
        self.error = error

    @override
    def choose_play(self, request: DecisionRequest) -> PlayId:
        """Fail."""
        raise self.error(request.kind.value)

    @override
    def cube_action(self, request: DecisionRequest) -> CubeAction:
        """Fail."""
        raise self.error(request.kind.value)

    @override
    def respond_double(self, request: DecisionRequest) -> DoubleResponse:
        """Fail."""
        raise self.error(request.kind.value)


class BadAnswerPolicy(Policy):
    """Answers what no request allows: a play id past the last play, wrong actions.

    Its cube answers break the policy's types on purpose, as an untyped policy could.
    """

    __slots__ = ()

    @override
    def choose_play(self, request: DecisionRequest) -> PlayId:
        """Return the id just past the last play."""
        return PlayId(len(request.plays))

    @override
    def cube_action(self, request: DecisionRequest) -> CubeAction:
        """Answer the turn's start with a take."""
        return Action.TAKE  # type: ignore[return-value]  # on purpose

    @override
    def respond_double(self, request: DecisionRequest) -> DoubleResponse:
        """Answer a double with a roll."""
        return Action.ROLL  # type: ignore[return-value]  # on purpose


_STARTS: list[int] = []
"""The process ids that ran :func:`mark_worker_started` in this interpreter."""


def mark_worker_started() -> None:
    """Record that this process started: a pool's worker initializer for the tests."""
    _STARTS.append(os.getpid())


class StartsSeenPolicy(Policy):
    """Plays the play numbered by how many times this process was marked started.

    Run in a pool whose initializer is :func:`mark_worker_started`, it answers 1 in
    every worker that ran the initializer once, whatever the number of decisions the
    worker made before; in a worker that never ran it, 0.
    """

    __slots__ = ()

    @override
    def choose_play(self, request: DecisionRequest) -> PlayId:
        """Return how many times this process started, as a play id."""
        return PlayId(len(_STARTS))

    @override
    def cube_action(self, request: DecisionRequest) -> CubeAction:
        """Roll."""
        return Action.ROLL

    @override
    def respond_double(self, request: DecisionRequest) -> DoubleResponse:
        """Take."""
        return Action.TAKE
