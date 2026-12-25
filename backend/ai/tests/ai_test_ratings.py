"""Helpers of the rating tests: a small round-robin's match log, played for real."""

from functools import cache

from backgammon_ai.arena.match_report import matches_json
from backgammon_ai.arena.registry import REGISTRY, Registry
from backgammon_ai.arena.roundrobin import RoundRobin, play_round_robin
from backgammon_engine import MatchSettings

QUICK = ("random", "heuristic", "pubeval")
"""Three built-in bots whose short matches take a fraction of a second."""


@cache
def small_log(  # noqa: PLR0913 (a log's parts, all keyword-only)
    *,
    seed: int = 1,
    names: tuple[str, ...] = QUICK,
    matches: int = 4,
    length: int = 3,
    max_cube: int = 64,
    duplicate: bool = True,
    registry: Registry = REGISTRY,
) -> str:
    """Play a small round-robin, and return its JSON match log.

    The same arguments give the same log, so it is played once.

    :param seed: The round-robin's seed.
    :param names: The bots, from the built-in registry.
    :param matches: The matches of each pair, even.
    :param length: The matches' length in points.
    :param max_cube: The cube's highest value; 1 plays without the cube.
    :param duplicate: Whether the matches are played in pairs with duplicate dice.
    :param registry: Where the bots' names are resolved.
    """
    plan = RoundRobin(
        names=names,
        matches=matches,
        seed=seed,
        settings=MatchSettings(
            length=length, crawford=True, jacoby=False, max_cube=max_cube
        ),
        duplicate=duplicate,
    )
    return matches_json(play_round_robin(plan, registry=registry, workers=1).log)
