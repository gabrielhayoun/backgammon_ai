"""Builders of the wire values the MCP server's tests use, as the server writes them.

The tests import this module as ``mcp_builders``. Every value is read from JSON text by
the protocol's own strict models, so a builder that makes something the protocol refuses
fails at once. A position is a dictionary of the points a side holds, in that side's own
numbering, which is how the protocol counts: the builders make the 26 slots.
"""

import json
from collections.abc import Mapping, Sequence
from typing import Final

from backgammon_protocol import (
    BotDecision,
    BotMatchDetail,
    BotMatches,
    BotMatchSummary,
    MatchSnapshot,
    PlayView,
)

MATCH: Final = "m-01a2a7ed"
"""The id of the match the builders make, unless told another."""

START: Final = {24: 2, 13: 5, 8: 3, 6: 5}
"""A side's checkers in the opening position, in its own numbering."""

type Position = Mapping[int, int]

ACTIONS: Final = {
    "turn": ["roll", "offer_double", "offer_resign"],
    "play": ["submit_play", "offer_resign"],
    "double": ["respond_double"],
    "resignation": ["respond_resign"],
    "next_game": ["ready"],
}
"""The commands each kind of decision lists, in the protocol's canonical order."""

PHASES: Final = {
    "turn": "turn_start",
    "play": "awaiting_play",
    "double": "cube_offered",
    "resignation": "resign_offered",
    "next_game": "game_over",
}
"""The phase a match is in while a decision of each kind is owed."""

ROLL_6_1: Final = (6, 1)


def slots(points: Position, *, bar: int = 0, off: int = 0) -> list[int]:
    """Return one side's 26 counts: borne off, the 24 points and the bar."""
    counts = [0] * 26
    counts[0] = off
    counts[25] = bar
    for point, checkers in points.items():
        counts[point] = checkers
    return counts


def move(start: int, end: int, die: int, *, hit: bool = False) -> dict[str, int | bool]:
    """Return one checker move, as the wire writes it (``from`` is a keyword)."""
    return {"from": start, "to": end, "die": die, "hit": hit}


def play(play_id: int, *moves: dict[str, int | bool]) -> PlayView:
    """Return a legal play: its id and its moves."""
    return PlayView.model_validate_json(json.dumps({"id": play_id, "moves": moves}))


OPENING_PLAYS: Final = (
    play(0, move(24, 18, 6), move(18, 17, 1)),
    play(1, move(13, 7, 6), move(8, 7, 1)),
    play(2, move(24, 18, 6), move(6, 5, 1)),
)
"""Three of the legal plays of a 6-1 in the opening position."""


def state(  # noqa: PLR0913 (the knobs of a test value, all keyword-only)
    phase: str = "turn_start",
    *,
    mine: Position = START,
    theirs: Position = START,
    my_bar: int = 0,
    their_bar: int = 0,
    my_off: int = 0,
    their_off: int = 0,
    side: str = "white",
    turn: str | None = None,
    dice: Sequence[int] | None = None,
    cube: int = 1,
    cube_owner: str | None = None,
    score: tuple[int, int] = (0, 0),
    length: int | None = 3,
    crawford: str = "none",
    resignation: str | None = None,
    winner: str | None = None,
    game: bool = True,
    max_cube: int = 64,
) -> dict[str, object]:
    """Return a match view: ``mine`` are the bot's points, ``theirs`` the opponent's.

    ``cube_owner`` is ``"me"`` or ``"them"``; ``score`` is the bot's, then the
    opponent's. The bot plays ``side``, and ``turn`` defaults to the bot.
    """
    other = "black" if side == "white" else "white"
    sides = {
        side: slots(mine, bar=my_bar, off=my_off),
        other: slots(theirs, bar=their_bar, off=their_off),
    }
    owner = {None: None, "me": side, "them": other}[cube_owner]
    points = {side: score[0], other: score[1]}
    on_turn = side if turn is None else turn
    the_game = {
        "board": sides,
        "turn": on_turn,
        "cube": {"value": cube, "owner": owner},
        "dice": list(dice) if dice is not None else None,
        "position_id": "4HPwATDgc/ABMA",
    }
    return {
        "settings": {
            "length": length,
            "crawford": length is not None,
            "jacoby": length is None,
            "max_cube": max_cube,
            "variant": "standard",
        },
        "phase": phase,
        "score": {"white": points["white"], "black": points["black"]},
        "game_number": 1 if game else 0,
        "crawford": crawford,
        "game": the_game if game else None,
        "resignation": resignation,
        "winner": winner,
    }


def decision(  # noqa: PLR0913 (the knobs of a test value, all keyword-only)
    kind: str = "turn",
    *,
    match_id: str = MATCH,
    turn_id: int = 1,
    side: str = "white",
    actions: Sequence[str] | None = None,
    plays: Sequence[PlayView] | None = None,
    view: Mapping[str, object] | None = None,
) -> BotDecision:
    """Return a decision of ``kind`` with the actions and plays that kind has."""
    listed = ACTIONS[kind] if actions is None else list(actions)
    legal = (
        (OPENING_PLAYS if plays is None else tuple(plays)) if kind == "play" else None
    )
    frame = {
        "type": "decision",
        "match_id": match_id,
        "turn_id": turn_id,
        "side": side,
        "kind": kind,
        "actions": listed,
        "state": view
        or state(
            PHASES[kind],
            side=side,
            dice=ROLL_6_1 if kind == "play" else None,
        ),
        "plays": None
        if legal is None
        else [json.loads(p.model_dump_json()) for p in legal],
        "deadline": None,
    }
    return BotDecision.model_validate_json(json.dumps(frame))


def _line(
    match_id: str, side: str, *, over: bool, won: bool, owes: bool
) -> dict[str, object]:
    """Return the line of a bot's match as a dictionary."""
    winner = side if won else ("black" if side == "white" else "white")
    return {
        "match_id": match_id,
        "side": side,
        "opponent": {"id": "bot-random", "display_name": "Random", "kind": "bot"},
        "format": {"type": "match", "length": 3},
        "score": {"white": 3 if over else 1, "black": 1 if over else 0},
        "status": "finished" if over else "in_progress",
        "owes_decision": owes,
        "winner": winner if over else None,
        "result": ("won" if won else "lost") if over else None,
        "started_at": "2026-12-25T09:30:00Z",
        "finished_at": "2026-12-25T09:41:00Z" if over else None,
    }


def summary(
    match_id: str = MATCH,
    *,
    side: str = "white",
    over: bool = False,
    won: bool = True,
    owes: bool = False,
) -> BotMatchSummary:
    """Return one line of a bot's matches: in progress, or over and won or lost."""
    frame = _line(match_id, side, over=over, won=won, owes=owes and not over)
    return BotMatchSummary.model_validate_json(json.dumps(frame))


def page(*lines: BotMatchSummary, next_cursor: str | None = None) -> BotMatches:
    """Return a page of a bot's matches."""
    return BotMatches(matches=lines, next_cursor=next_cursor)


def detail(  # noqa: PLR0913 (the knobs of a test value, all keyword-only)
    kind: str | None = "turn",
    *,
    match_id: str = MATCH,
    turn_id: int = 1,
    side: str = "white",
    won: bool = True,
    actions: Sequence[str] | None = None,
    plays: Sequence[PlayView] | None = None,
    view: Mapping[str, object] | None = None,
) -> BotMatchDetail:
    """Return a match in detail: owing a decision of ``kind``; over if ``None``.

    With ``None`` the opponent is to move, so nothing is owed, unless ``over`` says the
    match ended: ``kind="over"`` makes a finished match the bot won (or lost).
    """
    owed = (
        None
        if kind in (None, "over")
        else decision(
            str(kind),
            match_id=match_id,
            turn_id=turn_id,
            side=side,
            actions=actions,
            plays=plays,
            view=view,
        )
    )
    over = kind == "over"
    frame = _line(match_id, side, over=over, won=won, owes=owed is not None)
    frame["seq"] = turn_id
    if owed is not None:
        frame["state"] = json.loads(owed.state.model_dump_json())
    elif over:
        winner = side if won else ("black" if side == "white" else "white")
        frame["state"] = view or state(
            "match_over",
            side=side,
            score=(3, 1) if won else (1, 3),
            winner=winner,
            dice=None,
        )
    else:
        frame["state"] = view or state(
            "turn_start", side=side, turn="black" if side == "white" else "white"
        )
    frame["decision"] = None if owed is None else json.loads(owed.model_dump_json())
    return BotMatchDetail.model_validate_json(json.dumps(frame))


def snapshot(match_id: str = MATCH, *, side: str = "white") -> MatchSnapshot:
    """Return the match a ``POST /api/v1/bot/matches`` answers: the one just started."""
    other = "black" if side == "white" else "white"
    seats = {
        side: {"id": "bot-mcp", "display_name": "MCP bot", "kind": "bot"},
        other: {"id": "bot-random", "display_name": "Random", "kind": "bot"},
    }
    frame = {
        "match_id": match_id,
        "seq": 1,
        "seats": seats,
        "state": state("game_over", game=False, length=1),
    }
    return MatchSnapshot.model_validate_json(json.dumps(frame))
