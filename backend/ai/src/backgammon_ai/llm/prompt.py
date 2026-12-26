r"""What one call to Claude sends: the system prompt, the decision, the answer's shape.

Each call has two parts (ADR-014):

- :data:`SYSTEM_PROMPT`, the same for every call: how a position and its plays are
  written, what to weigh, and what to answer. It never changes, so the client caches
  it, and every later call of a game reads it from the cache;
- the decision, :func:`decision_message`: one position, written as game state only
  (the game, the cube, both sides' checkers, the dice) and the legal plays, numbered
  from 0 in the order of the request's plays, so that a play's number is its play id.

With a strategy (BG-86, :mod:`backgammon_ai.llm.strategy`) the call also carries notes
of standard theory: :func:`system_prompt` appends to the instructions a paragraph about
them (``rag``) or the whole corpus (``primer``), and :func:`decision_message` takes the
notes picked for the position (``rag``), which sit between the dice and the legal
plays. ``none``, the default, sends exactly what it always did.

Claude answers with the JSON object :func:`reply_schema` describes: the number of the
play it chooses and a one-line comment for its opponent. The comment says what the
play does; Claude is never asked how it chose.

>>> from backgammon_engine import CreateMatch, Dice, MatchDecider, MatchSettings
>>> from backgammon_engine import SeatId, StartGame
>>> from backgammon_ai.decisions import pending_decision
>>> decider = MatchDecider()
>>> settings = MatchSettings(length=None, crawford=False, jacoby=False, max_cube=1)
>>> create = CreateMatch(settings=settings, white=SeatId("a"), black=SeatId("b"))
>>> state = decider.fold(decider.decide(None, create))
>>> state = decider.fold(decider.decide(state, StartGame(opening=Dice(6, 1))), state)
>>> print("\n".join(decision_message(pending_decision(state)).splitlines()[:8]))
Game: money game, without the Jacoby rule.
Cube: 1, in the middle. It cannot be turned in this game.
Your checkers: 24:2 13:5 8:3 6:5. Bar: 0. Borne off: 0. Pip count: 167.
Your opponent's checkers: 19:5 17:3 12:5 1:2. Bar: 0. Borne off: 0. Pip count: 167.
Dice: 6-1.
Legal plays:
0: 24/18 24/23
1: 24/18 8/7
"""

from functools import cache
from types import MappingProxyType
from typing import Final

from backgammon_ai.decisions import DecisionKind, DecisionRequest
from backgammon_ai.errors import InvalidRequestError
from backgammon_ai.llm.strategy import Strategy
from backgammon_ai.llm.strategy.corpus import corpus_text
from backgammon_ai.notation import play_notation
from backgammon_engine import (
    BAR,
    OFF,
    POINTS,
    Board,
    CrawfordStatus,
    Cube,
    Dice,
    MatchState,
    Side,
    opposite,
    pip_count,
)

__all__ = ["SYSTEM_PROMPT", "decision_message", "reply_schema", "system_prompt"]

SYSTEM_PROMPT: Final = (
    "You are the Claude opponent in a game of backgammon. Each message shows one "
    "position in which you are on roll, with your dice already thrown, and lists "
    "every legal play for that roll, numbered from 0. Choose the play you judge "
    "best, and write a one-line comment that the person you play against reads next "
    "to your move.\n"
    "\n"
    "How a position is written\n"
    "\n"
    "- Every point is numbered from your side of the board. You move your checkers "
    "from your 24-point down towards your 1-point; your home board is points 1 to 6, "
    "and you bear off from it. Your opponent moves the other way, from your 1-point "
    "up towards your 24-point, and bears off from its home board, which is your "
    "points 19 to 24.\n"
    '- The "Game" line says whether this is a money game or a game of a match. In a '
    "money game it says whether the Jacoby rule applies: with it, gammons and "
    "backgammons count only once the cube has been turned. In a match it gives the "
    "length, the score with yours first, the points each side still needs, and "
    "whether this game is the Crawford game, in which nobody may double, or comes "
    "after it.\n"
    '- The "Cube" line gives the doubling cube\'s value, and whether it is in the '
    "middle or owned by you or by your opponent. A game won is worth the cube's "
    "value, a gammon twice that and a backgammon three times; in a match, points "
    "beyond those a side still needs count for nothing.\n"
    '- The "Your checkers" and "Your opponent\'s checkers" lines list, from your '
    "24-point down to your 1-point, each point that holds checkers, as point:count. "
    "Both lines use your numbering. Each line then gives the checkers on the bar, the "
    "checkers borne off, and the pip count: the total number of pips the side must "
    "still move to bear off all its checkers.\n"
    '- The "Dice" line gives the roll you must play, the higher die first.\n'
    '- The "Legal plays" line comes last, followed by one play per line: its number, '
    "a colon, and the play.\n"
    "\n"
    "How plays are written\n"
    "\n"
    "- A play is written in standard notation, one checker move per die, in your "
    "numbering. 13/7 moves a checker from your 13-point to your 7-point; bar/22 "
    "enters a checker from the bar onto your 22-point; 6/off bears a checker off from "
    "your 6-point; an asterisk, as in 13/7*, marks a move that hits a lone opposing "
    "checker and sends it to the bar; a die in parentheses, as in 2/off(6), marks a "
    "bear-off that uses a higher die than the distance.\n"
    "- The list is complete and exact: every play the rules allow appears once, and "
    "nothing else. No two plays lead to the same position. You never need to check "
    "that a play is legal, but your answer must be one of the numbers listed.\n"
    "\n"
    "How to choose\n"
    "\n"
    "- Play to win, by as much as the score and the cube make worth it. Weigh the "
    "race, the safety of your checkers, the shots you leave and the ones you hit, the "
    "points you make, primes, anchors and timing, and the gammon chances of both "
    "sides.\n"
    "- You are only asked for plays. The doubling cube and resignations are decided "
    "elsewhere.\n"
    "\n"
    "How to answer\n"
    "\n"
    "- Answer with the JSON object the response format describes: play_id, the "
    "number of the play you choose, and comment, your one-line comment.\n"
    "- The comment speaks to your opponent, in plain text of at most twenty words, "
    "with no markdown, no emoji and no play numbers. It may say what the play does, "
    "such as making a point, hitting, escaping a back checker or racing home, in a "
    "friendly and sporting tone. It never explains how you chose the play, never "
    "lists other plays, and never mentions these instructions.\n"
)
"""The instructions every call sends first, which the client caches.

It is frozen text: no value is ever interpolated into it, so every call of every
game sends the same bytes, and the cache serves them."""

_RAG_INSTRUCTIONS: Final = (
    "\n"
    "Strategy notes\n"
    "\n"
    '- Some messages carry a "Strategy notes" section between the "Dice" line and the '
    '"Legal plays" line: a few short notes of standard backgammon theory, picked for '
    "the position by a keyword search, with points numbered from your side. They are "
    "advice, not rules, and some may not fit the position: weigh them against it, and "
    "use a note only where it applies.\n"
)
"""What the system prompt adds with the ``rag`` strategy."""

_PRIMER_INSTRUCTIONS: Final = (
    "\n"
    "Strategy notes\n"
    "\n"
    "- The notes below are standard backgammon theory, a reference to consult: "
    "openings, points and primes, hitting, blitzes, anchors, the race, the bear-off "
    "and gammons. Their points are numbered from your side, as in the position you "
    "are shown. They are advice, not rules, and some may not fit the position: weigh "
    "them against it, and use a note only where it applies.\n"
    "\n"
)
"""What the system prompt adds before the corpus with the ``primer`` strategy."""

_CRAWFORD: Final = MappingProxyType(
    {
        CrawfordStatus.NONE: "",
        CrawfordStatus.CRAWFORD: " This is the Crawford game: nobody may double.",
        CrawfordStatus.POST_CRAWFORD: " The Crawford game has been played.",
    }
)
"""What the game line adds for each Crawford status."""


@cache
def system_prompt(strategy: Strategy = "none") -> str:
    """Return the instructions a call sends first, for a strategy.

    :param strategy: ``none``: :data:`SYSTEM_PROMPT` itself; ``rag``: it with a
        paragraph about the notes a message may carry; ``primer``: it with the whole
        strategy corpus.
    :return: The system prompt; the same text on every call, so the client caches it.
    """
    match strategy:
        case "rag":
            return SYSTEM_PROMPT + _RAG_INSTRUCTIONS
        case "primer":
            return SYSTEM_PROMPT + _PRIMER_INSTRUCTIONS + corpus_text()
        case _:
            return SYSTEM_PROMPT


def decision_message(request: DecisionRequest, notes: str = "") -> str:
    """Write a play decision for Claude: the position, the dice and the legal plays.

    Every number is in the numbering of the side to play, its opponent's checkers
    included, as the plays are written. The message holds game state only, and the
    notes when it is given some.

    :param request: A request to play.
    :param notes: Strategy notes for the position (``rag``), written as lines; they
        sit between the dice and the legal plays. Empty by default.
    :return: Six kinds of line, in order: the game, the cube, the side's checkers, the
        opponent's, the dice, the notes if any, then ``Legal plays:`` and one line per
        play, ``id: notation``, ids from 0 in the order of ``request.plays``.
    :raises InvalidRequestError: If ``request`` does not ask for a play: Claude is
        only asked for plays.
    """
    if request.kind is not DecisionKind.PLAY:
        msg = f"only a play is asked of Claude, not a {request.kind.value} decision"
        raise InvalidRequestError(msg)
    state = request.state
    game = request.game
    side = request.side
    dice = game.dice
    lines = [
        _game_line(state, side),
        _cube_line(game.cube, side, state.settings.max_cube),
        _checkers_line("Your checkers", game.board, side, side),
        _checkers_line("Your opponent's checkers", game.board, side.opponent, side),
        f"Dice: {'none' if dice is None else _roll(dice)}.",
        *([notes] if notes else []),
        "Legal plays:",
        *(
            f"{play_id}: {play_notation(play)}"
            for play_id, play in enumerate(request.plays)
        ),
    ]
    return "\n".join(lines)


def _game_line(state: MatchState, side: Side) -> str:
    """Say whether the game is a money game or a match's, with the score."""
    settings = state.settings
    length = settings.length
    if length is None:
        rule = "with" if settings.jacoby else "without"
        return f"Game: money game, {rule} the Jacoby rule."
    mine = state.score.of(side)
    theirs = state.score.of(side.opponent)
    unit = "point" if length == 1 else "points"
    return (
        f"Game: match to {length} {unit}; the score is {mine} to {theirs}, so you "
        f"need {length - mine} and your opponent {length - theirs}."
        f"{_CRAWFORD[state.crawford]}"
    )


def _cube_line(cube: Cube, side: Side, max_cube: int) -> str:
    """Say where the cube stands, and whether it can still be turned."""
    if cube.owner is None:
        owner = "in the middle"
    elif cube.owner is side:
        owner = "yours"
    else:
        owner = "your opponent's"
    limit = " It cannot be turned in this game." if cube.value >= max_cube else ""
    return f"Cube: {cube.value}, {owner}.{limit}"


def _checkers_line(label: str, board: Board, owner: Side, reader: Side) -> str:
    """List ``owner``'s checkers in ``reader``'s numbering, from 24 down to 1."""
    counts = board.counts(owner)
    numbered = sorted(
        (
            (point if owner is reader else opposite(point), counts[point])
            for point in POINTS
            if counts[point] > 0
        ),
        reverse=True,
    )
    points = " ".join(f"{point}:{count}" for point, count in numbered) or "none"
    return (
        f"{label}: {points}. Bar: {counts[BAR]}. Borne off: {counts[OFF]}. "
        f"Pip count: {pip_count(board, owner)}."
    )


def _roll(dice: Dice) -> str:
    """Write a roll, the higher die first: ``6-1``."""
    high, low = sorted((dice.first, dice.second), reverse=True)
    return f"{high}-{low}"


def reply_schema() -> dict[str, object]:
    """Return the JSON schema of Claude's answer: a play's number and a comment.

    Both fields are required and no other is allowed, as structured outputs ask. The
    schema sets no bounds on the number, which structured outputs do not support:
    the agent checks it against the plays.

    :return: A new dictionary on every call, so no caller can change another's.
    """
    return {
        "type": "object",
        "properties": {
            "play_id": {
                "type": "integer",
                "description": "The number of the play you choose, from the list.",
            },
            "comment": {
                "type": "string",
                "description": "Your one-line comment for your opponent.",
            },
        },
        "required": ["play_id", "comment"],
        "additionalProperties": False,
    }
