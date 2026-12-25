"""The views as text a model reads (BG-61).

Each tool returns structured content and, beside it, the same in plain words: a model
that reads the text needs nothing else, and one that reads the structure gets the same
facts. Every text ends by saying what the model may do next, in the names of the tools,
so that a model never has to guess the next call.
"""

from typing import Final

from backgammon_mcp.views import (
    ActionResult,
    Board,
    Counts,
    LegalPlays,
    MatchList,
    MatchStarted,
    MatchState,
    Owed,
    TurnWait,
)

__all__ = [
    "action_text",
    "matches_text",
    "owed_sentence",
    "plays_text",
    "started_text",
    "state_text",
    "wait_text",
]

_NOTATION: Final = (
    "Notation is from your side: 13/7 moves a checker from point 13 to point 7, bar is "
    "the bar, off is a checker borne off and * is a hit."
)


def state_text(state: MatchState) -> str:
    """Write a match for a model: the score, the position, and what it owes now."""
    lines = [
        f"Match {state.match_id}: you play {state.side} against {state.opponent}. "
        f"{state.format[0].upper()}{state.format[1:]}.",
        f"Score: you {state.score.you}, opponent {state.score.opponent}."
        f"{_game(state)}{_crawford(state)}",
    ]
    if state.board is not None:
        lines += _board(state.board, over=state.status == "finished")
    lines.append(owed_sentence(state))
    return "\n".join(lines)


def started_text(started: MatchStarted) -> str:
    """Write a match just started: that it began, how it stands and what to call."""
    return f"Started a new match.\n{state_text(started.state)}"


def owed_sentence(state: MatchState) -> str:
    """Say what the model owes now, and which tool answers it.

    :param state: The match, as the tools describe it.
    """
    owed = state.owed
    if state.status == "finished":
        return (
            f"The match is over: you {state.result}, "
            f"{state.score.you} to {state.score.opponent}. Nothing more to do."
        )
    if owed is None:
        return "You owe nothing now: the opponent is to move. Call wait_for_turn."
    return _decision_sentence(state, owed)


def _decision_sentence(state: MatchState, owed: Owed) -> str:
    """Say what a decision asks, and which tool answers it."""
    others = ", ".join(tool for tool in owed.tools if tool != "make_play")
    match owed.kind:
        case "play":
            return (
                f"You owe a play: {owed.legal_plays} legal plays. Call "
                f"list_legal_plays, then make_play with a play's id. You may also "
                f"call {others}."
            )
        case "turn":
            return (
                f"It is your turn to start. Choose one: {', '.join(owed.tools)} "
                "(roll_dice rolls; offer_double turns the cube before you roll)."
            )
        case "double":
            cube = 1 if state.board is None else state.board.cube.value
            return (
                f"The opponent has doubled: the cube would go from {cube} to "
                f"{cube * 2}. Call respond_to_double with take (play on at the higher "
                "stake) or drop (give up the game)."
            )
        case "resignation":
            return (
                f"The opponent offers to resign a {state.resignation} game. Call "
                "respond_to_resignation with accept true (take the points) or false."
            )
        case _:
            return (
                "The next game is waiting for you: call ready_for_next_game. If the "
                "other player was ready first the game has started: call wait_for_turn."
            )


def plays_text(plays: LegalPlays) -> str:
    """Write the legal plays, one a line, with their ids."""
    roll = "" if plays.dice is None else f" for {plays.dice[0]}-{plays.dice[1]}"
    lines = [
        f"Legal plays{roll} (turn {plays.turn_id}), {len(plays.plays)} in all. Pass "
        "one id, or its notation, to make_play: no other play is accepted.",
        *(f"  {choice.id}: {choice.notation}" for choice in plays.plays),
        _NOTATION,
    ]
    return "\n".join(lines)


def wait_text(wait: TurnWait) -> str:
    """Write what ``wait_for_turn`` found: the match, and the plays if one is owed."""
    head = {
        "your_turn": "It is your turn.",
        "match_over": "The match is over.",
        "keep_waiting": (
            "Nothing yet: the opponent is still to move. Call wait_for_turn again."
        ),
    }[wait.outcome]
    parts = [head, state_text(wait.state)]
    if wait.legal_plays is not None:
        parts.append(plays_text(wait.legal_plays))
    return "\n".join(parts)


def matches_text(listing: MatchList) -> str:
    """Write a page of the bot's matches, one a line."""
    if not listing.matches:
        return "You have no matches yet."
    lines = ["Your matches, newest first:"]
    for line in listing.matches:
        if line.status == "finished":
            how = f"finished, you {line.result}"
        else:
            how = "in progress, your turn" if line.your_turn else "in progress"
        lines.append(
            f"  {line.match_id}: against {line.opponent}, {line.format}, you "
            f"{line.score.you} to {line.score.opponent}, {how}"
        )
    if listing.next_cursor is not None:
        lines.append(f"More: call list_matches with cursor={listing.next_cursor!r}.")
    return "\n".join(lines)


def action_text(result: ActionResult) -> str:
    """Write what an action did and what to do next."""
    return f"{result.summary} {result.next_step}"


def _game(state: MatchState) -> str:
    """Name the game being played, once one has started."""
    return f" Game {state.game_number}." if state.game_number else ""


def _crawford(state: MatchState) -> str:
    """Say where the match stands under the Crawford rule, when it matters."""
    if state.crawford == "crawford":
        return " This is the Crawford game: nobody may double."
    if state.crawford == "post_crawford":
        return " The Crawford game is over."
    return ""


def _board(board: Board, *, over: bool) -> list[str]:
    """Write a position: the points, the bar, the tray, the pips, the cube, the dice.

    A position that ended the match has no dice to play and no side to move.
    """
    cube = board.cube
    if cube.owner is None:
        held = "in the middle: either player may double"
    elif cube.owner == "you":
        held = "yours: only you may double"
    else:
        held = "the opponent's: only the opponent may double"
    dice = (
        "not rolled yet"
        if board.dice is None
        else f"{board.dice[0]} and {board.dice[1]}"
    )
    return [
        "Position, on your numbering (you move from point 24 down to point 1; your "
        "home board is points 1 to 6; the bar is 25 and off is 0):",
        *(
            f"  point {point.point}: {point.owner} x{point.checkers}"
            for point in board.points
        ),
        f"Bar: {_counts(board.bar)}. Borne off: {_counts(board.borne_off)}. "
        f"Pips: {_counts(board.pips)}.",
        f"Cube: {cube.value}, {held}.",
        (
            f"Position id: {board.position_id}."
            if over
            else f"Dice: {dice}. On turn: {board.on_turn}. "
            f"Position id: {board.position_id}."
        ),
    ]


def _counts(counts: Counts) -> str:
    """Write a number for each player."""
    return f"you {counts.you}, opponent {counts.opponent}"
