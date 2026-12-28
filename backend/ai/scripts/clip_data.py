r"""Turn a recorded arena game, or a stretch of one, into the data of a clip (BG-89).

The arena's ``--record`` files hold every roll, every play and the models' comments
(BG-82, BG-83). ``make clip`` turns one game of one of them into a short vertical video,
and this script is its first step: Python reads the record with the engine, and writes a
small JSON that the board page and the composer read.

From the repository's root::

    uv run python backend/ai/scripts/clip_data.py RECORD --list
    uv run python backend/ai/scripts/clip_data.py RECORD --game N --list
    uv run python backend/ai/scripts/clip_data.py RECORD --game N [--steps A-B] \
        [--hook TEXT] [--viewer white|black] --out clip.json

``--list`` shows the games of a record, or with ``--game`` the steps of one (the step
numbers that ``--steps`` takes, as the tournament's report names them). The JSON holds:

- ``players`` (their bots and the names shown), ``title``, the ``hook`` line, the
  ``viewer`` (the side at the bottom of the board) and the ``result`` of the game;
- ``frames``: the position the clip starts from (``start``), then for each step the roll
  (``roll``: its dice on the board), each checker move (``move``: the position after it,
  with the model's comment and the play's notation) or a roll that cannot be played
  (``pass``), and for each its ``ms``, how long the clip stays on it;
- ``duration_ms``, which counts the title card and the end card, and which may not pass
  :data:`MAX_MS`.

A position is the engine's own: for each side, 26 counts indexed by that side's pip
numbers (0 borne off, 1 to 24 its points, 25 the bar). Nothing here works out a rule:
the engine replays the game and applies each move.
"""

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final, Literal, TypedDict

from backgammon_ai.arena.errors import ArenaError
from backgammon_ai.arena.recording import (
    CallRecord,
    RecordedFile,
    read_record,
    replay_session,
    walk_session,
)
from backgammon_ai.decisions import pending_decision
from backgammon_engine import (
    Board,
    Dice,
    MatchState,
    Phase,
    Side,
    apply_move,
    pip_count,
    starting_board,
)

__all__ = [
    "FORMAT",
    "MAX_MS",
    "ClipData",
    "ClipError",
    "Frame",
    "build_clip",
    "describe_games",
    "describe_steps",
    "hold_ms",
    "main",
    "parse_steps",
    "player_name",
]

FORMAT: Final = 1
"""The version of the clip data."""

MAX_MS: Final = 60_000
"""The longest a clip may be: the limit of the platforms' short videos."""

TITLE_MS: Final = 3_000
"""How long the title card stays."""

END_MS: Final = 4_000
"""How long the end card stays."""

START_MS: Final = 1_400
"""How long the position the clip starts from stays, before the first roll."""

ROLL_MS: Final = 1_000
"""How long a roll stays on the board before its checkers move."""

MOVE_MS: Final = 700
"""How long a checker's move stays."""

HIT_MS: Final = 1_000
"""How long a move that hits stays: the viewer needs a beat to see the bar."""

PLAIN_HOLD_MS: Final = 700
"""How long a play stays after its last move when nobody commented on it."""

BASE_HOLD_MS: Final = 1_800
"""The least a play with a comment stays after its last move."""

READ_MS_PER_CHARACTER: Final = 55
"""How much longer each character of a comment keeps the play on the screen."""

MOST_HOLD_MS: Final = 9_000
"""The most a comment keeps a play on the screen."""

type SideName = Literal["white", "black"]


class Position(TypedDict):
    """Where every checker is: each side's 26 counts, in its own pip numbers."""

    white: list[int]
    black: list[int]


class DiceOnBoard(TypedDict):
    """The dice on the board and the side whose they are."""

    roller: SideName
    values: list[int]


class MoveOnBoard(TypedDict):
    """One checker move, in the mover's pip numbers."""

    side: SideName
    start: int
    end: int
    hit: bool


class Frame(TypedDict):
    """One picture of the clip: a position, the dice, and what to say."""

    kind: Literal["start", "roll", "move", "pass"]
    step: int
    side: SideName | None
    position: Position
    pips: dict[str, int]
    dice: DiceOnBoard | None
    move: MoveOnBoard | None
    notation: str | None
    comment: str | None
    speaker: str | None
    ms: int


class Player(TypedDict):
    """A player: the bot's name in the arena, and how the clip shows it."""

    bot: str
    name: str


class Result(TypedDict):
    """How the game ended."""

    winner: SideName
    level: str
    points: int


class Source(TypedDict):
    """Where the clip comes from, so that it can be made again."""

    record: str
    game: int
    steps: list[int]


class ClipData(TypedDict):
    """Everything the board page and the composer need."""

    format: int
    title: str
    hook: str | None
    players: dict[str, Player]
    viewer: SideName
    result: Result | None
    complete: bool
    source: Source
    frames: list[Frame]
    duration_ms: int


class ClipError(ArenaError):
    """A clip cannot be made from what was asked; the message says what to change."""


_NAMES: Final = {
    "claude-opus-5-5": "Claude Opus 5.5",
    "claude-sonnet-5-5": "Claude Sonnet 5.5",
    "claude-haiku-5-5": "Claude Haiku 5.5",
    "claude-fable-5-2": "Claude Fable 5.2",
    "claude": "Claude",
    "chatgpt": "ChatGPT",
    "gpt-6-3-astra": "GPT 6.3 Astra",
    "gpt-6-luna": "GPT 6 Luna",
    "pubeval": "PubEval",
    "random": "Random bot",
    "heuristic": "Heuristic bot",
}
"""How the bots of the arena are shown, by name."""


def player_name(bot: str) -> str:
    """Return how a clip names a bot.

    :param bot: Its name in the arena, such as ``td-1ply`` or ``claude-opus-5-5``.
    :return: ``TD-Gammon 1-ply`` for the champion's bots, a person's name for the
        models, and the words of the name capitalised for the others.
    """
    if bot in _NAMES:
        return _NAMES[bot]
    stem, _, depth = bot.rpartition("-")
    if bot.startswith("td-") and depth.endswith("ply"):
        plies = f"{depth.removesuffix('ply')}-ply"
        if stem == "td":
            return f"TD-Gammon {plies}"
        words = [word.capitalize() for word in stem.removeprefix("td-").split("-")]
        return " ".join(["TD", *words, plies])
    return " ".join(word.capitalize() for word in bot.split("-"))


def hold_ms(comment: str | None) -> int:
    """Return how long a play stays on the screen after its last move.

    :param comment: What the model said about it, if it said anything.
    :return: Milliseconds: a beat for a play nobody commented on, and for a comment the
        time to read it, up to :data:`MOST_HOLD_MS`.
    """
    if comment is None:
        return PLAIN_HOLD_MS
    return min(MOST_HOLD_MS, BASE_HOLD_MS + READ_MS_PER_CHARACTER * len(comment))


def parse_steps(text: str) -> tuple[int, int]:
    """Read ``MOVES``: a step, or two steps joined by a dash.

    :param text: ``20-24``, or ``7`` for one step.
    :return: The first and the last step.
    :raises ClipError: If it is anything else, or the last step comes before the first.
    """
    parts = [part.strip() for part in text.split("-")]
    if not 1 <= len(parts) <= 2 or not all(part.isdecimal() for part in parts):  # noqa: PLR2004
        msg = f"MOVES is a step or a range of steps such as 20-24, not {text!r}"
        raise ClipError(msg)
    first, last = int(parts[0]), int(parts[-1])
    if last < first:
        msg = f"MOVES goes forward, as in 20-24, not {text!r}"
        raise ClipError(msg)
    return first, last


def _position(board: Board) -> Position:
    """Return a board as the page reads it."""
    return {"white": list(board.white), "black": list(board.black)}


def _pips(board: Board) -> dict[str, int]:
    """Return what each side has still to move."""
    return {
        "white": pip_count(board, Side.WHITE),
        "black": pip_count(board, Side.BLACK),
    }


def _dice(side: Side, dice: Dice | None) -> DiceOnBoard | None:
    """Return the dice as the page draws them; ``None`` when none are on the board."""
    if dice is None:
        return None
    return {"roller": side.value, "values": [dice.first, dice.second]}


def _frame(  # noqa: PLR0913 (a frame's parts, all keyword-only)
    kind: Literal["start", "roll", "move", "pass"],
    *,
    step: int,
    side: Side | None,
    board: Board,
    dice: DiceOnBoard | None,
    ms: int,
    move: MoveOnBoard | None = None,
    notation: str | None = None,
    comment: str | None = None,
    speaker: str | None = None,
) -> Frame:
    """Build a frame; the pips are those of its board."""
    return {
        "kind": kind,
        "step": step,
        "side": None if side is None else side.value,
        "position": _position(board),
        "pips": _pips(board),
        "dice": dice,
        "move": move,
        "notation": notation,
        "comment": comment,
        "speaker": speaker,
        "ms": ms,
    }


def _comment(step: Mapping[str, object]) -> str | None:
    """Return what the model said about a step's play, when its play stood."""
    calls = step.get("calls")
    if not isinstance(calls, list):
        return None
    stood = [
        CallRecord.from_json(call)
        for call in calls
        if isinstance(call, dict) and call.get("fallback") is None
    ]
    text = stood[-1].comment if stood else None
    return text.strip() if text is not None and text.strip() else None


def _session(
    record: RecordedFile, game: int
) -> tuple[Mapping[str, object], list[Mapping[str, object]]]:
    """Return the ``session`` line of game ``game``, and the lines of its steps.

    :raises ClipError: If the record holds no such game.
    """
    held: list[int] = []
    for head, lines in record.sessions():
        index = head.get("index")
        if isinstance(index, int):
            held.append(index)
        if index == game:
            return head, list(lines)
    msg = f"the record has no game {game}; it holds games {', '.join(map(str, held))}"
    raise ClipError(msg)


def _won(lines: Sequence[Mapping[str, object]]) -> Result | None:
    """Return how the game ended, from the ``won`` line."""
    for line in lines:
        if line["type"] == "won":
            winner, level, points = line["winner"], line["level"], line["points"]
            if (
                winner in {"white", "black"}
                and isinstance(level, str)
                and isinstance(points, int)
            ):
                return {
                    "winner": "white" if winner == "white" else "black",
                    "level": level,
                    "points": points,
                }
    return None


def _talker(steps: Sequence[Mapping[str, object]]) -> Side:
    """Return the side whose plays the models comment on: White when both or neither."""
    for side in (Side.WHITE, Side.BLACK):
        if any(step.get("calls") and step.get("side") == side.value for step in steps):
            return side
    return Side.WHITE


def build_clip(  # noqa: PLR0913 (what a clip is made from, all keyword-only)
    path: Path,
    game: int,
    *,
    steps: tuple[int, int] | None = None,
    viewer: Side | None = None,
    hook: str | None = None,
    max_ms: int = MAX_MS,
) -> ClipData:
    """Turn one game of a record, or a stretch of it, into the data of a clip.

    :param path: The record file (``.jsonl.gz``).
    :param game: The game's ``index`` in the record.
    :param steps: The first and the last step to show, as the report numbers them; the
        whole game when left out.
    :param viewer: The side at the bottom of the board; the side the models talk for
        when left out.
    :param hook: The line of the title card that says why to watch.
    :param max_ms: The longest the clip may be.
    :return: The clip's data.
    :raises ClipError: If the record has no such game or steps, a step is a decision the
        clip does not draw (a double or a resignation), or the clip is too long.
    """
    record = read_record(path)
    session, lines = _session(record, game)
    settings = record.settings
    walked = list(walk_session(settings, lines))
    before = [state for _, state in walked]
    after = [*before[1:], replay_session(settings, lines).state]
    total = len(walked)
    first, last = steps if steps is not None else (0, total - 1)
    if not 0 <= first <= last < total:
        msg = f"the game has steps 0 to {total - 1}, so {first}-{last} is out of it"
        raise ClipError(msg)
    names = {
        "white": player_name(str(session["white"])),
        "black": player_name(str(session["black"])),
    }
    talker = _talker([line for line, _ in walked])
    seat = talker if viewer is None else viewer
    frames = [_start(before[first], first)]
    for index in range(first, last + 1):
        line, state = walked[index]
        frames.extend(_step_frames(line, state, after[index], names))
    result = _won(lines)
    clip: ClipData = {
        "format": FORMAT,
        "title": f"{names['white']} vs {names['black']}",
        "hook": hook,
        "players": {
            side: {"bot": str(session[side]), "name": names[side]}
            for side in ("white", "black")
        },
        "viewer": seat.value,
        "result": result,
        "complete": last == total - 1,
        "source": {"record": path.name, "game": game, "steps": [first, last]},
        "frames": frames,
        "duration_ms": TITLE_MS + sum(frame["ms"] for frame in frames) + END_MS,
    }
    if clip["duration_ms"] > max_ms:
        msg = (
            f"the clip would last {clip['duration_ms'] / 1000:.1f} s, more than "
            f"{max_ms / 1000:.1f} s: choose fewer steps with MOVES=a-b "
            f"(the game has steps 0 to {total - 1}; --list shows them)"
        )
        raise ClipError(msg)
    return clip


def _start(state: MatchState, step: int) -> Frame:
    """Return the frame the clip starts from: the position before its first step."""
    game = state.game
    board = starting_board() if game is None else game.board
    dice = None if game is None else _dice(game.turn, game.dice)
    return _frame("start", step=step, side=None, board=board, dice=dice, ms=START_MS)


def _step_frames(
    line: Mapping[str, object],
    state: MatchState,
    after: MatchState,
    names: dict[str, str],
) -> list[Frame]:
    """Return the frames of one step: its roll, or the moves of its play.

    :raises ClipError: If the step is a decision the clip does not draw.
    """
    step, kind = int(str(line["n"])), line["kind"]
    if kind in {"opening", "roll"}:
        return [_roll_frame(line, step, after)]
    if kind != "play":
        msg = (
            f"step {step} is a {kind}, which a clip does not draw "
            "(the records are cubeless)"
        )
        raise ClipError(msg)
    return _play_frames(line, state, step, names)


def _roll_frame(line: Mapping[str, object], step: int, after: MatchState) -> Frame:
    """Return the frame of a roll: its dice on the board of the side that rolled.

    A roll that no checker can play (the side is on the bar against a closed board, say)
    passes the turn at once, so the match never awaits a play after it: that is a
    ``pass`` frame, which stays a beat longer.
    """
    game = after.game
    command = line["command"]
    assert isinstance(command, dict)  # noqa: S101 - written by the recorder
    values = [int(face) for face in command["dice"]]
    assert game is not None  # noqa: S101 - a roll belongs to a game
    awaits = after.phase is Phase.AWAITING_PLAY
    # A roll that can be played leaves its side on turn; one that cannot has passed it.
    side = game.turn if awaits else Side(command["side"])
    dice: DiceOnBoard = {"roller": side.value, "values": values}
    if not awaits:
        return _frame(
            "pass",
            step=step,
            side=side,
            board=game.board,
            dice=dice,
            ms=ROLL_MS + MOVE_MS,
            notation="No legal move",
        )
    return _frame("roll", step=step, side=side, board=game.board, dice=dice, ms=ROLL_MS)


def _play_frames(
    line: Mapping[str, object], state: MatchState, step: int, names: dict[str, str]
) -> list[Frame]:
    """Return a play's frames: the position after each checker move, then the hold."""
    game = state.game
    request = pending_decision(state)
    command = line["command"]
    assert game is not None  # noqa: S101 - a play follows a roll
    assert request is not None  # noqa: S101 - and the match awaits it
    assert isinstance(command, dict)  # noqa: S101 - written by the recorder
    play = request.plays[int(command["play_id"])]
    side = game.turn
    dice = _dice(side, game.dice)
    comment = _comment(line)
    speaker = names[side.value] if comment is not None else None
    notation = str(line.get("notation") or "")
    shown = {"notation": notation, "comment": comment, "speaker": speaker}
    frames: list[Frame] = []
    board = game.board
    for move in play.moves:
        board = apply_move(board, side, move)
        frames.append(
            _frame(
                "move",
                step=step,
                side=side,
                board=board,
                dice=dice,
                ms=HIT_MS if move.hit else MOVE_MS,
                move={
                    "side": side.value,
                    "start": int(move.from_point),
                    "end": int(move.to_point),
                    "hit": move.hit,
                },
                **shown,
            )
        )
    frames[-1]["ms"] += hold_ms(comment)
    return frames


def describe_games(path: Path) -> str:
    """List the games of a record: their index, players, result and number of steps."""
    record = read_record(path)
    rows: list[str] = []
    for head, lines in record.sessions():
        won = _won(lines)
        names = (player_name(str(head["white"])), player_name(str(head["black"])))
        outcome = (
            "unfinished"
            if won is None
            else f"{names[0 if won['winner'] == 'white' else 1]} wins "
            f"({won['level']}, {won['points']} points)"
        )
        count = sum(1 for line in lines if line["type"] == "step")
        rows.append(
            f"{head['index']!s:>4}  {names[0]} vs {names[1]}  {outcome}  {count} steps"
        )
    return "\n".join(rows)


def describe_steps(path: Path, game: int) -> str:
    """List the steps of one game: its number, the roll, the play and the words.

    :raises ClipError: If the record holds no such game.
    """
    record = read_record(path)
    _, lines = _session(record, game)
    rows: list[str] = []
    dice = ""
    for line in lines:
        if line["type"] != "step":
            continue
        command = line["command"]
        assert isinstance(command, dict)  # noqa: S101 - written by the recorder
        if "dice" in command:
            first, second = command["dice"]
            dice = f"{first}-{second}"
        side = line["side"] or "open"
        if line["kind"] == "play":
            said = _comment(line)
            rows.append(
                f"{line['n']!s:>4}  {side:<5} {dice}  {line['notation']!s:<22} "
                f"{said or ''}"
            )
        else:
            rows.append(f"{line['n']!s:>4}  {side:<5} {dice}")
    return "\n".join(rows)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command; the exit status is 0, or 2 when the clip cannot be made."""
    parser = argparse.ArgumentParser(
        prog="clip_data", description="Turn a recorded game into the data of a clip."
    )
    parser.add_argument("record", type=Path, help="a record file (.jsonl.gz)")
    parser.add_argument("--game", type=int, help="the game's index in the record")
    parser.add_argument("--steps", help="the steps to show, as 20-24 (the whole game)")
    parser.add_argument("--hook", help="the title card's line: why to watch")
    parser.add_argument("--viewer", choices=["white", "black"], help="the bottom side")
    parser.add_argument("--out", type=Path, help="where to write the clip's JSON")
    parser.add_argument("--list", action="store_true", help="list the games or steps")
    arguments = parser.parse_args(argv)
    try:
        if arguments.list:
            print(
                describe_games(arguments.record)
                if arguments.game is None
                else describe_steps(arguments.record, arguments.game)
            )
            return 0
        if arguments.game is None or arguments.out is None:
            msg = "give --game and --out (or --list to see the games)"
            raise ClipError(msg)
        steps = None if arguments.steps is None else parse_steps(arguments.steps)
        viewer = None if arguments.viewer is None else Side(arguments.viewer)
        clip = build_clip(
            arguments.record,
            arguments.game,
            steps=steps,
            viewer=viewer,
            hook=arguments.hook,
        )
        arguments.out.parent.mkdir(parents=True, exist_ok=True)
        arguments.out.write_text(json.dumps(clip, indent=1) + "\n", encoding="utf-8")
    except (ClipError, ArenaError, OSError) as error:
        print(f"clip_data: {error}", file=sys.stderr)
        return 2
    print(
        f"{clip['title']}: {len(clip['frames'])} frames, "
        f"{clip['duration_ms'] / 1000:.1f} s -> {arguments.out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
