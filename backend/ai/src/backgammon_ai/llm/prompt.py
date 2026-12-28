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

BG-91's modes put an engine's work in the same place (:mod:`backgammon_ai.advice`):
:func:`advice_text` writes the engine's top plays (``advice``, and ``explain``, in
which the engine's first play is played and Claude's comment explains it), and
:func:`examples_text` writes solved positions like the decision's (``examples``).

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

from collections.abc import Sequence
from functools import cache
from types import MappingProxyType
from typing import Final

from backgammon_ai.advice import Example, RankedPlay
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

__all__ = [
    "ADVICE_PLAYS",
    "SYSTEM_PROMPT",
    "advice_text",
    "decision_message",
    "examples_text",
    "reply_schema",
    "system_prompt",
]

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

_ADVICE_INSTRUCTIONS: Final = (
    "\n"
    "Engine analysis\n"
    "\n"
    '- Each message carries an "Engine analysis" section between the "Dice" line and '
    'the "Legal plays" line: the top plays of a backgammon engine, a neural network '
    "trained by playing itself, best first. For each it gives the equity the engine "
    "expects after the play, in points per game from -3 to +3 (higher is better for "
    "you), and its chances that you win the game and that you win a gammon. The "
    "engine plays at expert level, but it is not perfect. It is a tool to consult: "
    "the choice is yours.\n"
)
"""What the system prompt adds with the ``advice`` strategy (BG-91)."""

_EXAMPLES_INSTRUCTIONS: Final = (
    "\n"
    "Solved examples\n"
    "\n"
    '- Each message may carry a "Solved examples" section between the "Dice" line and '
    'the "Legal plays" line: a few positions from other games that resemble this '
    "one, with the same roll, each with the play a strong backgammon engine found "
    "best there and how much its next best play gives away. Points are numbered from "
    "your side, as in the position you are shown. A play that was best there may be "
    "neither legal nor best here: use the examples to see what matters in positions "
    "like this one, and weigh them against the position itself.\n"
)
"""What the system prompt adds with the ``examples`` strategy (BG-91)."""

_EXPLAIN_INSTRUCTIONS: Final = (
    "\n"
    "Explaining the engine's play\n"
    "\n"
    "- In this game a backgammon engine, a neural network trained by playing itself, "
    'chooses the plays, and you are its voice. Each message carries an "Engine '
    'analysis" section between the "Dice" line and the "Legal plays" line: the '
    "engine's top plays, best first, with the equity it expects after each, in points "
    "per game from -3 to +3, and its chances that you win the game and that you win "
    "a gammon. The engine plays the first.\n"
    "- Answer with the engine's first play as play_id. Your comment explains that "
    "play to a person learning the game, who watches: in plain words and at most "
    "twenty-five words, say what the play does and why the engine prefers it to the "
    "next best, from the analysis and the position. Do not quote equities; you may "
    "give a chance of winning. This replaces what is said above about the comment: "
    "here it explains the play, and it speaks to the person learning, not to an "
    "opponent.\n"
)
"""What the system prompt adds with the ``explain`` strategy (BG-91)."""

ADVICE_PLAYS: Final = 3
"""How many of the engine's plays the analysis shows, best first."""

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
        strategy corpus; ``advice``, ``examples`` and ``explain`` (BG-91): it with a
        paragraph about the engine's analysis, the solved examples, or the
        explanation that replaces the comment.
    :return: The system prompt; the same text on every call, so the client caches it.
    """
    match strategy:
        case "rag":
            return SYSTEM_PROMPT + _RAG_INSTRUCTIONS
        case "primer":
            return SYSTEM_PROMPT + _PRIMER_INSTRUCTIONS + corpus_text()
        case "advice":
            return SYSTEM_PROMPT + _ADVICE_INSTRUCTIONS
        case "examples":
            return SYSTEM_PROMPT + _EXAMPLES_INSTRUCTIONS
        case "explain":
            return SYSTEM_PROMPT + _EXPLAIN_INSTRUCTIONS
        case _:
            return SYSTEM_PROMPT


def decision_message(request: DecisionRequest, notes: str = "") -> str:
    """Write a play decision for Claude: the position, the dice and the legal plays.

    Every number is in the numbering of the side to play, its opponent's checkers
    included, as the plays are written. The message holds game state only, and the
    notes when it is given some.

    :param request: A request to play.
    :param notes: Strategy notes for the position (``rag``), or the engine's work
        (BG-91: :func:`advice_text`, :func:`examples_text`), written as lines; they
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


def advice_text(
    request: DecisionRequest,
    ranking: Sequence[RankedPlay],
    label: str,
) -> str:
    """Write an engine's analysis of a decision: its top plays, best first (BG-91).

    :param request: The decision, whose plays the ranking numbers.
    :param ranking: Every legal play, the engine's best first.
    :param label: The engine's name, such as ``TD Expert Deep, 1-ply``.
    :return: A heading, then one line for each of the first :data:`ADVICE_PLAYS`
        plays: its number, its notation, its equity (and how much less than the
        first's), and the chances of a win and of a gammon; empty for no play.
    """
    top = list(ranking[:ADVICE_PLAYS])
    if not top:
        return ""
    best = top[0].equity
    lines = [f"Engine analysis ({label}), its top plays, best first:"]
    for number, ranked in enumerate(top):
        gap = "" if number == 0 else f" ({best - ranked.equity:.3f} less)"
        lines.append(
            f"- play {ranked.play_id}: {play_notation(request.plays[ranked.play_id])}. "
            f"Equity {ranked.equity:+.3f}{gap}; wins {ranked.win:.0%}, "
            f"gammons {ranked.gammon:.0%}."
        )
    return "\n".join(lines)


def examples_text(examples: Sequence[Example]) -> str:
    """Write solved positions like a decision's, each with the engine's best play.

    :param examples: The positions, the closest first.
    :return: A heading, then one numbered line for each: both sides' checkers in the
        reader's numbering, the best play and what the next best gives away; empty
        when there is none.
    """
    if not examples:
        return ""
    lines = [
        "Solved examples: positions from other games like this one, with the same "
        "roll, and the engine's best play in each:"
    ]
    lines.extend(
        f"{number}. Your checkers: {_counts_text(example.on_roll, own=True)}. "
        f"Your opponent's: {_counts_text(example.opponent, own=False)}. "
        f"Best play: {example.best}; the next best, {example.second}, gives away "
        f"{example.margin:.3f}."
        for number, example in enumerate(examples, start=1)
    )
    return "\n".join(lines)


def _counts_text(counts: Sequence[int], *, own: bool) -> str:
    """List a side's checkers from the reader's 24-point down, then bar, off, pips."""
    numbered = sorted(
        (
            (point if own else opposite(point), counts[point])
            for point in POINTS
            if counts[point] > 0
        ),
        reverse=True,
    )
    points = " ".join(f"{point}:{count}" for point, count in numbered) or "none"
    pips = sum(point * counts[point] for point in POINTS) + 25 * counts[BAR]
    return f"{points}, bar {counts[BAR]}, off {counts[OFF]}, pip count {pips}"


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
