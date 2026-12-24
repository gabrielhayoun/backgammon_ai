"""The terminal mode: a person plays a bot, or another person, by typing moves.

- :func:`board_text` draws the board as ASCII text, from one side's point of view;
- :class:`Console` writes lines and asks questions, on streams it is given;
- :class:`TerminalSeat` is a person's seat: it shows the board, the dice and the
  legal plays, numbered, and reads the play the person chooses;
- :class:`Narrator` tells each game as it goes, by colour.

The person never moves a checker on a board of their own: they choose one of the
legal plays the engine lists, by its number or by its notation
(:func:`~backgammon_ai.notation.find_play`), and the decider checks the play again
(ADR-003, ADR-004).
"""

from collections.abc import Sequence
from types import MappingProxyType
from typing import Final, TextIO, override

from backgammon_ai.arena.errors import PlayerQuitError
from backgammon_ai.arena.games import Observer
from backgammon_ai.arena.report import labels
from backgammon_ai.arena.seats import Seat
from backgammon_ai.decisions import (
    Action,
    Decision,
    DecisionKind,
    DecisionRequest,
    forced_decision,
)
from backgammon_ai.errors import NotationError
from backgammon_ai.notation import find_play, play_notation
from backgammon_engine import (
    BAR,
    OFF,
    Board,
    Dice,
    DiceRolled,
    Event,
    GameWon,
    MatchState,
    OpeningRolled,
    PlayId,
    PlayMade,
    Point,
    Side,
    TurnPassed,
    WinLevel,
    opposite,
    pip_count,
)

__all__ = ["SYMBOLS", "Console", "Narrator", "TerminalSeat", "board_text"]

SYMBOLS: Final = MappingProxyType({Side.WHITE: "X", Side.BLACK: "O"})
"""How checkers are drawn: White's as ``X``, Black's as ``O``."""

_ROWS: Final = 5
"""The rows of checkers in each half of the board; a taller stack shows its count in
the row nearest the middle."""

_TOP: Final = (tuple(range(13, 19)), tuple(range(19, 25)))
"""The points of the top half, left to right, in the viewer's numbering."""

_BOTTOM: Final = (tuple(range(12, 6, -1)), tuple(range(6, 0, -1)))
"""The points of the bottom half, left to right: the viewer's home board on the
right."""

_BORDER: Final = "+------------------+---+------------------+"
_MIDDLE: Final = "|                  |BAR|                  |"


def board_text(board: Board, perspective: Side) -> str:
    """Draw ``board`` as ASCII text, from ``perspective``'s side of the table.

    Points are numbered in ``perspective``'s own numbering: its home board, points 1
    to 6, sits at the bottom right, and it moves its checkers anticlockwise, from 24
    at the top right to 1. Each point shows its stack, from the edge of the board
    towards the middle; a stack of more than five checkers shows its count in its
    fifth row. The last line gives each side's checkers on the bar, borne off, and
    its pip count, the viewer's side first.

    :param board: The position.
    :param perspective: The side whose point of view the board is drawn from.
    :return: Fifteen lines of text, without a final newline.
    """
    top = [_row(board, perspective, _TOP, row) for row in range(1, _ROWS + 1)]
    bottom = [_row(board, perspective, _BOTTOM, row) for row in range(_ROWS, 0, -1)]
    sides = (perspective, perspective.opponent)
    return "\n".join(
        [
            _labels(_TOP),
            _BORDER,
            *top,
            _MIDDLE,
            *bottom,
            _BORDER,
            _labels(_BOTTOM),
            " ".join(_side_line(board, side) for side in sides),
        ]
    )


def _labels(points: tuple[tuple[int, ...], tuple[int, ...]]) -> str:
    """Return a line of point numbers, each above or below its stacks."""
    left, right = ("".join(f"{point:>2} " for point in half) for half in points)
    return f" {left}     {right}".rstrip()


def _row(
    board: Board,
    perspective: Side,
    points: tuple[tuple[int, ...], tuple[int, ...]],
    row: int,
) -> str:
    """Return one row of a half of the board: row 1 at the edge, row 5 by the middle."""
    left, right = (
        "".join(_cell(board, perspective, point, row) for point in half)
        for half in points
    )
    return f"|{left}|   |{right}|"


def _cell(board: Board, perspective: Side, point: int, row: int) -> str:
    """Return what one point shows in one row: a checker, a count or nothing."""
    side = perspective
    count = board.counts(side)[point]
    if count == 0:
        side = perspective.opponent
        count = board.counts(side)[opposite(Point(point))]
    if count < row:
        return "   "
    if row == _ROWS and count > _ROWS:
        return f"{count:>2} "
    return f" {SYMBOLS[side]} "


def _side_line(board: Board, side: Side) -> str:
    """Return a side's checkers on the bar, borne off, and its pip count."""
    counts = board.counts(side)
    return (
        f"{SYMBOLS[side]}: {counts[BAR]} on the bar, {counts[OFF]} off, "
        f"{pip_count(board, side)} pips."
    )


class Console:
    """Writes lines to a person and reads their answers, on the streams it is given.

    When its input is not an interactive terminal, such as a script piped in, it
    writes each answer it reads after its prompt, as a terminal would have echoed
    it, so a scripted session reads like a played one.

    :param reader: Where the person's answers come from.
    :param writer: Where everything shown to the person goes.
    """

    __slots__ = ("_echo", "reader", "writer")

    def __init__(self, reader: TextIO, writer: TextIO) -> None:
        """Keep the streams, and whether answers must be echoed."""
        self.reader = reader
        self.writer = writer
        self._echo = not reader.isatty()

    def say(self, text: str = "") -> None:
        """Write ``text`` and end the line.

        :param text: The line; an empty line by default.
        """
        self.writer.write(f"{text}\n")

    def ask(self, prompt: str) -> str | None:
        """Write ``prompt``, then read one answer.

        :param prompt: The question, on the line the answer follows.
        :return: The answer without surrounding spaces, or ``None`` at the end of
            the input.
        """
        self.writer.write(prompt)
        self.writer.flush()
        line = self.reader.readline()
        if not line:
            self.writer.write("\n")
            return None
        answer = line.strip()
        if self._echo:
            self.writer.write(f"{answer}\n")
        return answer


_QUIT: Final = frozenset({"q", "quit"})
"""The answers that end the session."""

_HINT: Final = "Type the number of a play, or its moves such as 13/7 8/7; q quits."


class TerminalSeat(Seat):
    """A person's seat at the terminal: the person types each decision.

    A forced decision is taken at once. For a play, the person sees the board from
    their side, the dice and the legal plays, numbered from 1 in notation, and types
    a number or a play; for any other choice, they type its name, such as ``take``.
    A wrong answer is explained, and the question asked again.

    :param console: Where the person reads and types.
    :raises PlayerQuitError: From :meth:`decide`, when the person types ``q`` or
        ``quit``, or when their input ends.
    """

    __slots__ = ("console",)

    def __init__(self, console: Console) -> None:
        """Keep the console."""
        self.console = console

    @override
    def decide(self, request: DecisionRequest) -> Decision:
        """Return the person's decision, or the forced one."""
        forced = forced_decision(request)
        if forced is not None:
            return forced
        self.console.say()
        self.console.say(board_text(request.game.board, request.side))
        if request.kind is DecisionKind.PLAY:
            return self._play(request)
        return self._action(request)

    def _play(self, request: DecisionRequest) -> Decision:
        """List the legal plays, and read until one is chosen."""
        dice = request.game.dice
        roll = f" {_roll(dice)}" if dice is not None else ""
        self.console.say(f"{_colour(request.side)} to play{roll}:")
        for number, play in enumerate(request.plays, start=1):
            self.console.say(f"{number:>4}. {play_notation(play)}")
        while True:
            chosen = self._chosen_play(self._ask("Your play: "), request)
            if chosen is not None:
                return Decision(action=Action.PLAY, play_id=chosen)

    def _chosen_play(self, answer: str, request: DecisionRequest) -> PlayId | None:
        """Return the play ``answer`` chooses, or explain why it chooses none."""
        plays = len(request.plays)
        if not answer:
            self.console.say(_HINT)
            return None
        if answer.isdecimal():
            number = int(answer)
            if 1 <= number <= plays:
                return PlayId(number - 1)
            self.console.say(f"Choose a number from 1 to {plays}.")
            return None
        try:
            return find_play(answer, request.plays)
        except NotationError as error:
            self.console.say(_sentence(str(error)))
            return None

    def _action(self, request: DecisionRequest) -> Decision:
        """Read the name of one of the actions the request allows."""
        allowed = [action for action in Action if action in request.options]
        choices = " or ".join(action.value for action in allowed)
        self.console.say(f"{_colour(request.side)} to {choices}.")
        while True:
            answer = self._ask(f"Your choice ({choices}): ").lower()
            for action in allowed:
                if answer == action.value:
                    return Decision(action=action)
            self.console.say(f"Answer {choices}.")

    def _ask(self, prompt: str) -> str:
        """Ask the person, and stop the session if they quit or their input ends.

        :raises PlayerQuitError: If the person quits, or the input ends.
        """
        answer = self.console.ask(prompt)
        if answer is None or answer.lower() in _QUIT:
            msg = "the person at the terminal left the table"
            raise PlayerQuitError(msg)
        return answer


class Narrator(Observer):
    """Tells each game of a run as it goes, by colour, for a person to follow.

    It introduces each game with who plays which colour, then tells the opening
    roll, every roll, play and pass, and the win with its points. The rest of a
    game's bookkeeping goes untold.

    :param console: Where the story is told.
    :param names: The two contenders' names, in order.
    :param games: How many games the run plays.
    """

    __slots__ = ("console", "games", "names")

    def __init__(self, console: Console, names: tuple[str, str], games: int) -> None:
        """Keep the console, the contenders' names and the number of games."""
        self.console = console
        self.names = labels(*names)
        self.games = games

    @override
    def game_started(self, index: int, first: Side) -> None:
        """Say which game starts, and who plays White and who plays Black."""
        white, black = self.names if first is Side.WHITE else self.names[::-1]
        self.console.say()
        self.console.say(
            f"Game {index + 1} of {self.games}. White ({SYMBOLS[Side.WHITE]}): "
            f"{white}. Black ({SYMBOLS[Side.BLACK]}): {black}."
        )

    @override
    def events_recorded(self, events: Sequence[Event], state: MatchState) -> None:
        """Tell the events that a person follows, one line each."""
        for event in events:
            line = _told(event)
            if line is not None:
                self.console.say(line)


_LEVELS: Final = MappingProxyType(
    {
        WinLevel.SINGLE: "a single game",
        WinLevel.GAMMON: "a gammon",
        WinLevel.BACKGAMMON: "a backgammon",
    }
)
"""How a win at each level is told."""


def _told(event: Event) -> str | None:
    """Return the line that tells ``event``, or ``None`` for one that goes untold."""
    match event:
        case OpeningRolled(dice=dice, opener=None):
            line = (
                f"Opening roll: White {dice.first}, Black {dice.second}. "
                "A tie: roll again."
            )
        case OpeningRolled(dice=dice, opener=Side() as opener):
            line = (
                f"Opening roll: White {dice.first}, Black {dice.second}. "
                f"{_colour(opener)} plays first."
            )
        case DiceRolled(side=side, dice=dice):
            line = f"{_colour(side)} rolls {_roll(dice)}."
        case PlayMade(side=side, play=play):
            line = f"{_colour(side)} plays {play_notation(play)}."
        case TurnPassed(side=side):
            line = f"{_colour(side)} cannot move."
        case GameWon(winner=winner, level=level, points=points):
            unit = "point" if points == 1 else "points"
            line = f"{_colour(winner)} wins {_LEVELS[level]}: {points} {unit}."
        case _:
            return None
    return line


def _roll(dice: Dice) -> str:
    """Write a roll for people, high die first: ``6-1``."""
    high, low = sorted((dice.first, dice.second), reverse=True)
    return f"{high}-{low}"


def _colour(side: Side) -> str:
    """Name a side's colour for people: ``White`` or ``Black``."""
    return side.name.title()


def _sentence(text: str) -> str:
    """Write an error's message as a sentence: a capital first, a full stop last."""
    return f"{text[:1].upper()}{text[1:]}."
