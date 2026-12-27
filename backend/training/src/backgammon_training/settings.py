"""The learner's settings, and the learning-rate schedule.

:class:`TrainingSettings` holds everything that decides what a run learns (spec BG-54,
Q003; ADR-013 decision 6): the seed, the network's size and the scale of its first
weights, the trace decay (lambda), the learning rate and how it decays, and how many
games are played on one snapshot of the weights. The same settings give the same
weights, bit for bit, whatever the number of worker processes.

The learning rate falls in a straight line, from :data:`RATE_START` at game 0 to
:data:`RATE_END` at the planned number of games, and stays there after it::

    rate(game) = rate_start * (1 - p) + rate_end * p,  p = min(game, planned) / planned

The settings travel in a checkpoint's manifest, as the provenance's hyperparameters
(:meth:`TrainingSettings.hyperparameters`), so a run resumes with what it had
(:meth:`TrainingSettings.from_provenance`).

**The network's shape** (BG-87, Q007) is ``hidden_units`` hidden units, and, for a
network of two hidden layers, ``second_units`` more in a second layer; ``encoding`` is
the name of the encoding it reads. A manifest records ``hidden_units``, as it always
did, and ``second_units`` only for two layers; the encoding is the manifest's own field,
so an old run folder, which has neither, resumes as the one-layer Tesauro network it is.
"""

import math
from dataclasses import dataclass
from typing import Final

from backgammon_ai.td import (
    ENCODING_ID,
    HIDDEN_UNITS,
    INITIAL_SCALE,
    Hyperparameter,
    InvalidNetworkError,
    Provenance,
    get_encoding,
)
from backgammon_training.errors import TrainingSettingsError

__all__ = [
    "ALGORITHM",
    "PLANNED_GAMES",
    "RATE_END",
    "RATE_START",
    "TRACE_DECAY",
    "TrainingSettings",
]

ALGORITHM: Final = "td-lambda-greedy-0ply"
"""What a checkpoint's manifest says of how its weights were learned."""

TRACE_DECAY: Final = 0.7
"""Lambda: how much of an earlier position's trace is kept at each move."""

RATE_START: Final = 0.1
"""The learning rate of the first game."""

RATE_END: Final = 0.01
"""The learning rate from the planned number of games on."""

PLANNED_GAMES: Final = 100_000
"""The games over which the learning rate falls, unless a run says otherwise."""

_FIELDS: Final = (
    "hidden_units",
    "initial_scale",
    "trace_decay",
    "rate_start",
    "rate_end",
    "planned_games",
    "round_size",
)
"""The settings a manifest records beside the seed, in the order they are written."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TrainingSettings:
    """What a run learns with: every number that changes the weights it ends on.

    :param seed: The run's seed: 0 or more. It draws the first weights, and the dice of
        every game.
    :param hidden_units: The network's hidden units, in its first hidden layer: 1 or
        more.
    :param initial_scale: The first weights are drawn uniformly between minus this and
        this: a positive, finite number.
    :param trace_decay: Lambda, from 0 to 1.
    :param rate_start: The learning rate of the first game: a positive number.
    :param rate_end: The learning rate once the planned games are played: a positive
        number, at most ``rate_start``.
    :param planned_games: The games over which the rate falls: 1 or more.
    :param round_size: How many games are played on one snapshot of the weights before
        the learner replays them: 1 or more. With 1, each game is played on the
        weights the last one left; a larger round lets worker processes play its games
        at once, at the price of games played on weights a round old.
    :param second_units: The units of a second hidden layer: 1 or more, or ``None`` for
        a network of one hidden layer.
    :param encoding: The name of the encoding the network reads
        (:mod:`~backgammon_ai.td.encodings`).
    :raises TrainingSettingsError: If a setting is out of range or of the wrong type;
        ``True`` and ``False`` are refused as numbers.

    >>> settings = TrainingSettings(seed=1, planned_games=10)
    >>> (
    ...     settings.learning_rate(0),
    ...     settings.learning_rate(10),
    ...     settings.learning_rate(99),
    ... )
    (0.1, 0.01, 0.01)
    """

    seed: int
    hidden_units: int = HIDDEN_UNITS
    initial_scale: float = INITIAL_SCALE
    trace_decay: float = TRACE_DECAY
    rate_start: float = RATE_START
    rate_end: float = RATE_END
    planned_games: int = PLANNED_GAMES
    round_size: int = 1
    second_units: int | None = None
    encoding: str = ENCODING_ID

    def __post_init__(self) -> None:
        """Check every setting."""
        _whole("seed", self.seed, 0)
        _whole("hidden_units", self.hidden_units, 1)
        if self.second_units is not None:
            _whole("second_units", self.second_units, 1)
        try:
            get_encoding(self.encoding)
        except InvalidNetworkError as error:
            raise TrainingSettingsError(str(error)) from error
        _whole("planned_games", self.planned_games, 1)
        _whole("round_size", self.round_size, 1)
        _number("initial_scale", self.initial_scale)
        _number("trace_decay", self.trace_decay)
        _number("rate_start", self.rate_start)
        _number("rate_end", self.rate_end)
        if not self.initial_scale > 0:
            msg = f"initial_scale: a positive number, not {self.initial_scale!r}"
            raise TrainingSettingsError(msg)
        if not 0 <= self.trace_decay <= 1:
            msg = f"trace_decay: a number from 0 to 1, not {self.trace_decay!r}"
            raise TrainingSettingsError(msg)
        if not 0 < self.rate_end <= self.rate_start:
            msg = (
                "the learning rate falls from rate_start to rate_end, both positive: "
                f"not {self.rate_start!r} to {self.rate_end!r}"
            )
            raise TrainingSettingsError(msg)

    @property
    def hidden_layers(self) -> tuple[int, ...]:
        """The units of each hidden layer: one number, or two."""
        if self.second_units is None:
            return (self.hidden_units,)
        return (self.hidden_units, self.second_units)

    @property
    def inputs(self) -> int:
        """How many inputs the encoding makes."""
        return get_encoding(self.encoding).inputs

    def learning_rate(self, game: int) -> float:
        """Return the learning rate of the game with index ``game``, from 0.

        :param game: The game's index in the run: 0 or more.
        :return: ``rate_start`` at game 0, falling in a straight line to ``rate_end``
            at ``planned_games`` and staying there, both ends exactly.
        """
        progress = min(game, self.planned_games) / self.planned_games
        return self.rate_start * (1.0 - progress) + self.rate_end * progress

    def hyperparameters(self) -> dict[str, Hyperparameter]:
        """Return the settings as a manifest's provenance records them.

        The seed is the provenance's own field, so it is not among them, nor is the
        encoding, which is the manifest's. ``second_units`` is there only for a network
        of two hidden layers.
        """
        values: dict[str, Hyperparameter] = {"algorithm": ALGORITHM}
        for name in _FIELDS:
            values[name] = getattr(self, name)
        if self.second_units is not None:
            values["second_units"] = self.second_units
        return values

    @classmethod
    def from_provenance(
        cls, provenance: Provenance, encoding: str = ENCODING_ID
    ) -> "TrainingSettings":
        """Return the settings a checkpoint's provenance records.

        :param provenance: The provenance of a model this package wrote.
        :param encoding: The name of the encoding of the checkpoint's manifest.
        :raises TrainingSettingsError: If the hyperparameters are not those of this
            learner: another algorithm, a setting missing or out of range.
        """
        recorded = provenance.hyperparameters
        if recorded.get("algorithm") != ALGORITHM:
            msg = (
                f"the checkpoint was not learned by {ALGORITHM!r}, but by "
                f"{recorded.get('algorithm')!r}"
            )
            raise TrainingSettingsError(msg)
        missing = [name for name in _FIELDS if name not in recorded]
        if missing:
            msg = f"the checkpoint's hyperparameters lack {', '.join(missing)}"
            raise TrainingSettingsError(msg)
        return cls(
            seed=provenance.seed,
            hidden_units=_whole("hidden_units", recorded["hidden_units"], 1),
            initial_scale=_number("initial_scale", recorded["initial_scale"]),
            trace_decay=_number("trace_decay", recorded["trace_decay"]),
            rate_start=_number("rate_start", recorded["rate_start"]),
            rate_end=_number("rate_end", recorded["rate_end"]),
            planned_games=_whole("planned_games", recorded["planned_games"], 1),
            round_size=_whole("round_size", recorded["round_size"], 1),
            second_units=(
                _whole("second_units", recorded["second_units"], 1)
                if "second_units" in recorded
                else None
            ),
            encoding=encoding,
        )


def _whole(name: str, value: object, minimum: int) -> int:
    """Return ``value`` if it is a whole number of at least ``minimum``, else refuse."""
    if type(value) is not int or value < minimum:
        msg = f"{name}: a whole number, {minimum} or more, not {value!r}"
        raise TrainingSettingsError(msg)
    return value


def _number(name: str, value: object) -> float:
    """Return ``value`` as a float if it is a finite number, else refuse."""
    if (
        isinstance(value, bool)
        or not isinstance(value, int | float)
        or not math.isfinite(value)
    ):
        msg = f"{name}: a finite number, not {value!r}"
        raise TrainingSettingsError(msg)
    return float(value)
