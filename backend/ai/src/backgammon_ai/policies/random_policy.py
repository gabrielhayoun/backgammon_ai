"""The random bot: any legal play, picked uniformly at random, and no cube.

It is the bottom rung of the bot ladder, the opponent of the first playable games,
and the baseline every other bot must beat.
"""

import random
from typing import Final, override

from backgammon_ai.decisions import Action, DecisionRequest
from backgammon_ai.policy import CubeAction, DoubleResponse, Policy
from backgammon_engine import PlayId

__all__ = ["RandomPolicy"]

_KEY_BITS: Final = 64
"""The size of the key the policy draws from its random source."""


class RandomPolicy(Policy):
    """Plays a legal play picked uniformly at random; never doubles, always takes.

    The randomness comes from an injected source, so a seeded source gives
    reproducible play. The policy draws one key from it when it is built, and then
    picks each play with a generator seeded by that key and the match state. That
    makes it stateless (ADR-012): the same request always gets the same play, the
    same seed always gives the same choices, and a copy in a worker process decides
    exactly as the original would. A state that recurs exactly, with the same score
    and game number, gets the same play again.

    Without a cube, its games are decided on the board: it never doubles, and it
    takes every double.

    :param rng: The random source, seeded for reproducible play. It is read once.

    >>> from backgammon_ai.decisions import pending_decision
    >>> from backgammon_engine import CreateMatch, Dice, MatchDecider, MatchSettings
    >>> from backgammon_engine import SeatId, StartGame
    >>> decider = MatchDecider()
    >>> settings = MatchSettings(length=1, crawford=False, jacoby=False)
    >>> create = CreateMatch(settings=settings, white=SeatId("a"), black=SeatId("b"))
    >>> state = decider.fold(decider.decide(None, create))
    >>> state = decider.fold(
    ...     decider.decide(state, StartGame(opening=Dice(6, 1))), state
    ... )
    >>> request = pending_decision(state)
    >>> first = RandomPolicy(random.Random(2026)).choose_play(request)
    >>> first == RandomPolicy(random.Random(2026)).choose_play(request)
    True
    >>> 0 <= first < len(request.plays) == 10
    True
    """

    __slots__ = ("_key",)

    def __init__(self, rng: random.Random) -> None:
        """Draw the policy's key from ``rng``."""
        self._key = rng.getrandbits(_KEY_BITS)

    @override
    def choose_play(self, request: DecisionRequest) -> PlayId:
        """Return the id of a play picked uniformly among the request's plays.

        The generator is seeded with the key and the state's ``repr``, which lists
        every field of the match. A string seed is hashed with SHA-512, the same way
        in every process.
        """
        seed = f"{self._key}/{request.state!r}"
        generator = random.Random(seed)  # noqa: S311 - game play, not a secret
        return PlayId(generator.randrange(len(request.plays)))

    @override
    def cube_action(self, request: DecisionRequest) -> CubeAction:
        """Never double: roll."""
        return Action.ROLL

    @override
    def respond_double(self, request: DecisionRequest) -> DoubleResponse:
        """Take every double."""
        return Action.TAKE
