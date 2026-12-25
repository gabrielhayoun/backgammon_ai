"""What the tools return as structured content: the match, written for a model (BG-61).

The platform's wire models name the sides ``white`` and ``black`` and count each side's
points from its own end, so a client that reads them must translate. The server does it
once: every view here is from the bot's own seat. ``you`` is the bot, ``opponent`` the
other player, and every point number is the bot's own (it moves from 24 toward 1, and
the opponent's checkers are shown on that same numbering), which is also how the legal
plays are written. Each tool returns one of these as MCP structured content, beside a
text that says the same in words; the models' JSON Schemas are the tools' output
schemas.

The views hold no rule: they describe what the server said, and the server stays the
authority (ADR-003).
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from backgammon_protocol import CrawfordStatus, DecisionKind, Phase, Side

__all__ = [
    "ActionResult",
    "Board",
    "Counts",
    "Cube",
    "LegalPlays",
    "MatchLine",
    "MatchList",
    "MatchStarted",
    "MatchState",
    "Owed",
    "PlayChoice",
    "PointView",
    "Score",
    "TurnWait",
    "Who",
]

type Who = Literal["you", "opponent"]
"""A player, from the bot's seat."""


class View(BaseModel):
    """The base of every view: a frozen value; attribute docstrings are its schema."""

    model_config = ConfigDict(frozen=True, use_attribute_docstrings=True)


class Counts(View):
    """A number for each player."""

    you: int
    """Yours."""

    opponent: int
    """The opponent's."""


class Score(Counts):
    """The points each player has won in the match."""


class PointView(View):
    """A point that holds checkers, on your numbering."""

    point: int
    """The point, 1 to 24; you move from 24 toward 1 and bear off from 1 to 6."""

    owner: Who
    """Whose checkers stand there."""

    checkers: int
    """How many."""


class Cube(View):
    """The doubling cube."""

    value: int
    """What it shows: 1, 2, 4, 8 and so on."""

    owner: Who | None
    """Who owns it and may double next; none while it is in the middle, where either
    player may double."""


class Board(View):
    """The position of the game in progress."""

    points: tuple[PointView, ...]
    """Every point that holds checkers, from 24 down to 1."""

    bar: Counts
    """The checkers on the bar. A player with any must enter them before any other move,
    on the opponent's home board: your bar entries go to points 24 down to 19."""

    borne_off: Counts
    """The checkers taken off the board."""

    pips: Counts
    """Each player's pip count: the sum of the distances to bear off, 25 for a checker
    on the bar. The lower, the closer to winning the race."""

    on_turn: Who
    """Who is to move: while a double or a resignation is pending, the player who
    offered it."""

    dice: tuple[int, int] | None
    """The dice to play, or none before the roll. A double has four moves."""

    cube: Cube
    """The cube."""

    position_id: str
    """GNU Backgammon's Position ID of the board, for reports."""


class Owed(View):
    """What you owe now: the decision the match waits on you for."""

    kind: DecisionKind
    """``turn`` to roll, double or resign; ``play`` to choose a play; ``double`` to take
    or drop a double; ``resignation`` to accept or refuse one; ``next_game`` to say you
    are ready."""

    turn_id: int
    """The decision's number, which the server checks: a command that answers an older
    one is refused as stale."""

    tools: tuple[str, ...]
    """The tools that act on it now."""

    legal_plays: int | None
    """For a play, how many legal plays there are; none otherwise."""


class MatchState(View):
    """A match as it stands, from your seat."""

    match_id: str
    """The match."""

    side: Side
    """The side you play, in the platform's words: ``white`` or ``black``."""

    opponent: str
    """The opponent's name."""

    format: str
    """How the match is scored."""

    status: Literal["in_progress", "finished"]
    """Whether the match is still played."""

    result: Literal["won", "lost"] | None
    """How it ended for you, once finished."""

    score: Score
    """The match score."""

    game_number: int
    """The game being played, from 1; 0 before the first starts."""

    crawford: CrawfordStatus
    """``crawford`` for the Crawford game, where nobody may double; ``post_crawford``
    after it; ``none`` otherwise."""

    phase: Phase
    """The match's phase."""

    board: Board | None
    """The position, once a game has started."""

    resignation: str | None
    """The level of a pending resignation: ``single``, ``gammon`` or ``backgammon``."""

    owed: Owed | None
    """What you owe now; none when the opponent is to move or the match is over."""


class MatchStarted(View):
    """A match that was just started: its id, and how it stands."""

    match_id: str
    """The new match, which the other tools take."""

    state: MatchState
    """The match as it stands: the first game has started, or is about to. The opening
    roll decides who plays first, so ``owed`` is none when the opponent opens."""


class PlayChoice(View):
    """One legal play."""

    id: int
    """The number to pass to ``make_play``."""

    notation: str
    """The moves, from your side: ``13/7 8/7``; ``bar`` is the bar, ``off`` a checker
    borne off, ``*`` a hit."""


class LegalPlays(View):
    """Every legal play of your roll: the only plays the server accepts."""

    match_id: str
    """The match."""

    turn_id: int
    """The decision these plays belong to."""

    dice: tuple[int, int] | None
    """The roll."""

    plays: tuple[PlayChoice, ...]
    """The legal plays, by id."""


class TurnWait(View):
    """The answer of ``wait_for_turn``."""

    outcome: Literal["your_turn", "match_over", "keep_waiting"]
    """``your_turn``: you owe a decision, which ``state`` describes. ``match_over``: no
    more decisions will come. ``keep_waiting``: the opponent is still to move; call
    ``wait_for_turn`` again."""

    state: MatchState
    """The match, as it stands now."""

    legal_plays: LegalPlays | None
    """When you owe a play, its legal plays."""


class MatchLine(View):
    """One of your matches, in a list."""

    match_id: str
    """The match."""

    opponent: str
    """The opponent's name."""

    format: str
    """How the match is scored."""

    score: Score
    """The match score."""

    status: Literal["in_progress", "finished"]
    """Whether the match is still played."""

    your_turn: bool
    """Whether the match waits on you now."""

    result: Literal["won", "lost"] | None
    """How it ended for you, once finished."""


class MatchList(View):
    """A page of your matches, newest first."""

    matches: tuple[MatchLine, ...]
    """The page."""

    next_cursor: str | None
    """Pass it as ``cursor`` to get the next, older page; none on the last."""


class ActionResult(View):
    """What an action did."""

    match_id: str
    """The match."""

    action: str
    """The tool that was called."""

    duplicate: bool
    """Whether the server had applied this very command already: it changed nothing."""

    summary: str
    """What was done."""

    next_step: str
    """What to do next."""
