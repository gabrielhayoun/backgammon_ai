"""The engine's exceptions, in one hierarchy rooted in :class:`EngineError`.

Every error the engine raises on purpose is an :class:`EngineError`, so a caller can
catch all of them with one ``except`` clause, or a single kind precisely:

- :class:`InvalidValueError` and its subclasses report a value object built from data
  that breaks one of its invariants. They are also :class:`ValueError` instances, so
  generic validation code (Pydantic validators, for example) handles them too. Two of
  them report GNU Backgammon IDs that cannot be decoded, or values that the IDs cannot
  hold: :class:`InvalidPositionIdError` and :class:`InvalidMatchIdError`.
- :class:`UnknownVariantError` and :class:`UnknownPlayError` report a lookup that
  found nothing: no variant under a name, no play under an id. They are also
  :class:`LookupError` instances.
- :class:`IllegalMoveError` reports a checker move that the rules forbid in the
  position where it is played. It is also a :class:`ValueError`.
- :class:`IllegalCommandError` and its subclasses report a command that the match
  cannot accept in its current state: the phase does not accept it
  (:class:`WrongPhaseError`), the side may not act now (:class:`WrongSideError`), or
  the doubling cube is not available (:class:`CubeUnavailableError` and its three
  reasons). They are also :class:`ValueError` instances.
"""

__all__ = [
    "CheckerCountError",
    "CrawfordCubeError",
    "CubeLimitError",
    "CubeOwnerError",
    "CubeUnavailableError",
    "DicePhaseError",
    "EngineError",
    "IllegalCommandError",
    "IllegalMoveError",
    "InvalidBoardError",
    "InvalidCubeError",
    "InvalidDiceError",
    "InvalidGraphError",
    "InvalidMatchIdError",
    "InvalidMoveError",
    "InvalidPointError",
    "InvalidPositionIdError",
    "InvalidSettingsError",
    "InvalidStateError",
    "InvalidValueError",
    "InvalidVariantError",
    "NegativeCountError",
    "SharedPointError",
    "UnknownPlayError",
    "UnknownVariantError",
    "WrongPhaseError",
    "WrongSideError",
]


class EngineError(Exception):
    """Base class of every error the engine raises on purpose."""


class InvalidValueError(EngineError, ValueError):
    """A value object was given data that breaks one of its invariants."""


class InvalidPointError(InvalidValueError):
    """A point number is outside the range an operation accepts."""


class InvalidBoardError(InvalidValueError):
    """A board does not describe a possible position."""


class NegativeCountError(InvalidBoardError):
    """A board slot holds a negative number of checkers."""


class CheckerCountError(InvalidBoardError):
    """A side does not have exactly its variant's number of checkers.

    Checkers on the bar and borne-off checkers count: a side never gains or loses
    a checker during a game.
    """


class SharedPointError(InvalidBoardError):
    """Both sides have checkers on the same point."""


class InvalidDiceError(InvalidValueError):
    """A die shows something other than 1 to 6."""


class InvalidMoveError(InvalidValueError):
    """A checker move or a play is impossible, whatever the position."""


class InvalidCubeError(InvalidValueError):
    """The doubling cube shows a value that is not a power of two."""


class InvalidVariantError(InvalidValueError):
    """A variant's definition is inconsistent."""


class InvalidSettingsError(InvalidValueError):
    """Match settings are out of range or contradict each other."""


class InvalidStateError(InvalidValueError):
    """A game or match state is inconsistent."""


class DicePhaseError(InvalidStateError):
    """Dice are present while no play is awaited, or missing while one is."""


class InvalidGraphError(InvalidValueError):
    """A legal-move graph's nodes, edges and plays do not fit together.

    A node's id is not its place in the list, an edge leads back or nowhere, a node
    cannot be reached, or the leaves do not match the plays.
    """


class InvalidPositionIdError(InvalidValueError):
    """A string is not a valid GNU Backgammon Position ID, or a position cannot be one.

    A Position ID has 14 characters of the base64 alphabet and describes a possible
    position of the variant it is read for. A variant with more than 15 checkers a side
    does not fit its 80 bits.
    """


class InvalidMatchIdError(InvalidValueError):
    """A string is not a valid GNU Backgammon Match ID, or a match state cannot be one.

    A Match ID has 12 characters of the base64 alphabet, and its fields must describe
    a match state the engine can hold, in agreement with the settings it is read with.
    Lengths and scores above 32767, and cubes above 32768, do not fit its fields.
    """


class UnknownVariantError(EngineError, LookupError):
    """No variant is registered under the requested name."""


class UnknownPlayError(EngineError, LookupError):
    """A play id names no leaf of the legal-move graph it is looked up in."""


class IllegalMoveError(EngineError, ValueError):
    """A checker move breaks the rules in the position where it is played.

    The move itself is a valid value (compare :class:`InvalidMoveError`): it is the
    position that forbids it, because the checker is not there, the landing point is
    closed, a checker waits on the bar, or bearing off is not allowed yet.
    """


class IllegalCommandError(EngineError, ValueError):
    """A command breaks the rules of the match in the state where it is sent.

    The command itself is a valid value (compare :class:`InvalidValueError`): it is
    the state of the match that refuses it. The subclasses say why, so a server can
    turn each into its own error code.
    """


class WrongPhaseError(IllegalCommandError):
    """The match's phase does not accept the command.

    The transition table of :mod:`backgammon_engine.match.transitions` lists the
    commands each phase accepts: doubling after rolling, playing before rolling, or
    any command once the match is over, are refused this way.
    """


class WrongSideError(IllegalCommandError):
    """The command comes from a side that may not act now.

    Only the side on turn rolls, plays, doubles and offers to resign; only its
    opponent answers a double or a resignation.
    """


class CubeUnavailableError(IllegalCommandError):
    """The doubling cube cannot be turned now; the subclasses say why."""


class CrawfordCubeError(CubeUnavailableError):
    """Nobody may double in the Crawford game."""


class CubeOwnerError(CubeUnavailableError):
    """The opponent owns the cube: only the cube's owner may double it again."""


class CubeLimitError(CubeUnavailableError):
    """Doubling would take the cube above the match's maximum."""
