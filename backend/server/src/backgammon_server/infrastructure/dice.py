"""The dice sources: unpredictable dice for play, and seeded dice for reproducible runs.

Dice enter a match only through a dice source (ADR-004): the use cases draw a roll,
pass it to the engine in a command, and commit the resulting event before anyone sees
it, so a restart never rolls again.

- :class:`SecureDiceSource` serves live play: nobody can predict its dice, not even
  someone who has seen every roll so far.
- :class:`SeededDiceSource` serves tests and reproducible runs: the same seed gives the
  same dice. It must never serve live play.
"""

import random
import secrets

from backgammon_engine import DIE_FACES, Dice, DieFace

__all__ = ["SecureDiceSource", "SeededDiceSource"]


class SecureDiceSource:
    """Dice from the operating system's secure random source, through :mod:`secrets`.

    >>> SecureDiceSource().roll().first in DIE_FACES
    True
    """

    __slots__ = ()

    def roll(self) -> Dice:
        """Roll two dice that nobody can predict."""
        return Dice(_secure_face(), _secure_face())


class SeededDiceSource:
    """Dice that come in the same order for the same seed.

    Each die is drawn from :meth:`random.Random.random`, whose sequence for a given
    integer seed Python promises to keep from one version to the next, so a seed names
    the same dice wherever the tests run.

    :param seed: The seed.

    >>> SeededDiceSource(2026).roll() == SeededDiceSource(2026).roll()
    True
    """

    __slots__ = ("_random",)

    def __init__(self, seed: int) -> None:
        """Seed the generator."""
        # Reproducible dice for tests and replays only; live play uses SecureDiceSource.
        self._random = random.Random(seed)  # noqa: S311

    def roll(self) -> Dice:
        """Roll the next two dice of the seeded sequence."""
        return Dice(self._face(), self._face())

    def _face(self) -> DieFace:
        """Draw one die."""
        return DIE_FACES[int(self._random.random() * len(DIE_FACES))]


def _secure_face() -> DieFace:
    """Draw one die from the secure source."""
    return DIE_FACES[secrets.randbelow(len(DIE_FACES))]
