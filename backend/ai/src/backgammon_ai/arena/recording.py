r"""Recorded games: what a run writes, and how a record is read back and replayed.

``--record DIR`` writes every game or match the arena plays as JSON Lines, gzipped
(BG-82). The format, version :data:`FORMAT`, has one JSON object per line, each with a
``type``:

- ``header``, the first line of every file: ``format``, ``part`` (files of a series or
  a pair are numbered from 1, and a new one starts after a game once the file is
  :data:`MAX_FILE_BYTES` long, so each stays under 500 KB), ``kind`` (``series`` or
  ``roundrobin``), ``bots`` (their names, the first seat first), ``seed``,
  ``duplicate`` and ``settings`` (``length``, ``crawford``, ``jacoby``,
  ``max_cube``), and ``strategy`` (``rag`` or ``primer``) when the LLM bots of the run
  read strategy notes (BG-86); a record without one was made with ``none``;
- ``session``, one for each game of a series or match of a round-robin: ``index``,
  ``white`` and ``black`` (the bots' names), ``seed`` and, in a round-robin, ``pair``;
- ``step``, one for each decision or opening roll of the session: ``n``, ``side``
  (``null`` for an opening roll), ``kind`` (``opening``, ``roll``, ``play``,
  ``respond_double`` or ``respond_resign``), ``forced`` (no seat was asked),
  ``command`` (the engine's command as data, with its dice), ``notation`` (a play's
  checker moves) and ``calls`` (the LLM calls this decision made, if any);
- ``won``, after the step that ended a game: ``game``, ``winner``, ``level`` and
  ``points``;
- ``end``, the last line of the session: ``complete`` (``false`` when the run stopped
  in it) and ``spent_usd``, the run's spend so far.

A call holds the ``model`` that answered (and ``requested`` when another was asked),
its ``effort``, its ``latency`` in seconds, the tokens (``input_tokens``,
``output_tokens``, ``cache_write_tokens``, ``cache_read_tokens``), ``cost_usd``, the
run's ``spent_usd`` after it, and either the ``play_id`` and ``comment`` that stood or
the ``fallback`` reason. No prompt, no answer text and no key is recorded, and no
wall-clock time: a record of two policy bots is the same bytes on every run of a seed.

The steps hold the engine's commands, so :func:`replay_session` rebuilds a session
from them with the match decider alone, and :func:`check_session` compares what it
finds with the ``won`` lines.
"""

import gzip
import io
import json
import threading
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from backgammon_ai.arena.errors import ArenaError
from backgammon_ai.decisions import Decision, DecisionRequest, forced_decision
from backgammon_ai.notation import play_notation
from backgammon_engine import (
    AcceptResignation,
    Command,
    CreateMatch,
    Dice,
    DropDouble,
    Event,
    GameWon,
    MatchDecider,
    MatchSettings,
    MatchState,
    OfferDouble,
    PlayId,
    RejectResignation,
    Roll,
    SeatId,
    Side,
    StartGame,
    SubmitPlay,
    TakeDouble,
)

__all__ = [
    "FORMAT",
    "MAX_FILE_BYTES",
    "CallCollector",
    "CallRecord",
    "CorpusRef",
    "GameTape",
    "InvalidRecordError",
    "RecordWriter",
    "RecordedFile",
    "Replay",
    "check_session",
    "command_from_json",
    "command_to_json",
    "read_record",
    "replay_session",
    "settings_from_json",
    "settings_to_json",
    "strategy_header",
    "walk_session",
]

FORMAT: Final = 1
"""The version of the record format."""

MAX_FILE_BYTES: Final = 400_000
"""A file is closed after a game once it is this long, so it stays under 500 KB."""

type Line = dict[str, object]
"""One line of a record: a JSON object."""


class InvalidRecordError(ArenaError, ValueError):
    """A record cannot be read or replayed: it is not what the writer wrote.

    The message says where and what, and never quotes a line.
    """


@dataclass(frozen=True, slots=True, kw_only=True)
class CallRecord:
    """One LLM call, as a record holds it.

    :param model: The model that answered.
    :param effort: The effort the call was made at.
    :param latency: Seconds the call took; ``None`` if unknown.
    :param input_tokens: Input tokens read in full.
    :param output_tokens: Output tokens, thinking included.
    :param cache_write_tokens: Input tokens written to the cache.
    :param cache_read_tokens: Input tokens read from the cache.
    :param cost_usd: The cost in US dollars; ``None`` when nothing came back.
    :param spent_usd: The run's spend after this call; ``None`` with no ledger.
    :param play_id: The play the model chose, when it stood.
    :param comment: The model's comment, when its play stood.
    :param fallback: Why the fallback played instead, when the play did not stand.
    :param requested: The model asked, when another one answered.
    """

    model: str
    effort: str
    latency: float | None
    input_tokens: int
    output_tokens: int
    cache_write_tokens: int
    cache_read_tokens: int
    cost_usd: float | None
    spent_usd: float | None
    play_id: int | None
    comment: str | None
    fallback: str | None
    requested: str | None = None

    def to_json(self) -> Line:
        """Return the call as a JSON object, with its numbers rounded."""
        line: Line = {
            "model": self.model,
            "effort": self.effort,
            "latency": None if self.latency is None else round(self.latency, 3),
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cache_write_tokens": self.cache_write_tokens,
            "cache_read_tokens": self.cache_read_tokens,
            "cost_usd": None if self.cost_usd is None else round(self.cost_usd, 8),
            "spent_usd": None if self.spent_usd is None else round(self.spent_usd, 6),
            "play_id": self.play_id,
            "comment": self.comment,
            "fallback": self.fallback,
        }
        if self.requested is not None:
            line["requested"] = self.requested
        return line

    @classmethod
    def from_json(cls, data: Mapping[str, object]) -> "CallRecord":
        """Read a call written by :meth:`to_json`.

        :param data: The call's JSON object.
        :raises InvalidRecordError: If a field is missing or of the wrong type.
        """
        try:
            return cls(
                model=_text(data, "model"),
                effort=_text(data, "effort"),
                latency=_maybe(data, "latency", _real),
                input_tokens=_whole(data, "input_tokens"),
                output_tokens=_whole(data, "output_tokens"),
                cache_write_tokens=_whole(data, "cache_write_tokens"),
                cache_read_tokens=_whole(data, "cache_read_tokens"),
                cost_usd=_maybe(data, "cost_usd", _real),
                spent_usd=_maybe(data, "spent_usd", _real),
                play_id=_maybe(data, "play_id", _whole),
                comment=_maybe(data, "comment", _text),
                fallback=_maybe(data, "fallback", _text),
                requested=_maybe(data, "requested", _text),
            )
        except (KeyError, TypeError) as error:
            msg = f"a call of the record is malformed: {error}"
            raise InvalidRecordError(msg) from error


def _text(data: Mapping[str, object], key: str) -> str:
    """Return a text field.

    :raises KeyError: If it is missing.
    :raises TypeError: If it is not a text.
    """
    value = data[key]
    if not isinstance(value, str):
        msg = f"{key} is not a text"
        raise TypeError(msg)
    return value


def _whole(data: Mapping[str, object], key: str) -> int:
    """Return a whole-number field; a boolean is not one.

    :raises KeyError: If it is missing.
    :raises TypeError: If it is not a whole number.
    """
    value = data[key]
    if isinstance(value, bool) or not isinstance(value, int):
        msg = f"{key} is not a whole number"
        raise TypeError(msg)
    return value


def _real(data: Mapping[str, object], key: str) -> float:
    """Return a numeric field, a whole number read as a float.

    :raises KeyError: If it is missing.
    :raises TypeError: If it is not a number.
    """
    value = data[key]
    if isinstance(value, bool) or not isinstance(value, int | float):
        msg = f"{key} is not a number"
        raise TypeError(msg)
    return float(value)


def _maybe[T](
    data: Mapping[str, object], key: str, read: Callable[[Mapping[str, object], str], T]
) -> T | None:
    """Return a field read by ``read``, or ``None`` when it is missing or null."""
    return None if data.get(key) is None else read(data, key)


class CallCollector:
    """Holds the calls an agent made until the step that made them is recorded.

    One collector serves the seats of one game, match or unit, which run one decision
    at a time: the bot's callback :meth:`add` s each call, and the tape :meth:`drain` s
    them into the step.
    """

    __slots__ = ("_calls", "cost_usd", "count")

    def __init__(self) -> None:
        """Start with no calls and no cost."""
        self._calls: list[CallRecord] = []
        self.cost_usd = 0.0
        self.count = 0

    def add(self, call: CallRecord) -> None:
        """Hold a call, and add its cost and the call itself to the totals."""
        self._calls.append(call)
        self.cost_usd += call.cost_usd or 0.0
        self.count += 1

    def drain(self) -> list[CallRecord]:
        """Return the calls held, and hold none."""
        calls, self._calls = self._calls, []
        return calls


_STEP_KINDS: Final = "opening"


@dataclass(frozen=True, slots=True, kw_only=True)
class CorpusRef:
    """The corpus a run's ``rag`` looks in, when it is not the packaged notes (BG-90).

    A record names such a corpus by its label and its digest and never by its text:
    the corpus may be a copyrighted book that stays on the owner's machine.

    :param path: The corpus's folder, for the bots; no record holds it.
    :param label: The short name a header and the report use.
    :param digest: A short hash of every section, so that two runs name the same
        corpus only if they read the same text.
    """

    path: str
    label: str
    digest: str


def strategy_header(strategy: str, corpus: CorpusRef | None = None) -> Line:
    """Return what a record's header adds for a strategy (BG-86, BG-90).

    :param strategy: ``none``, ``rag`` or ``primer``: the strategy notes the LLM bots
        of the run read.
    :param corpus: The corpus ``rag`` looks in instead of the packaged notes, if any.
    :return: Nothing for ``none``, so a record made without a strategy is the bytes it
        was before the option existed; else ``{"strategy": ...}``, with the corpus's
        label and digest under ``strategy_corpus`` when there is one.
    """
    if strategy == "none":
        return {}
    if corpus is None:
        return {"strategy": strategy}
    return {
        "strategy": strategy,
        "strategy_corpus": {"label": corpus.label, "digest": corpus.digest},
    }


def settings_to_json(settings: MatchSettings) -> Line:
    """Return the rules of a session as a JSON object."""
    return {
        "length": settings.length,
        "crawford": settings.crawford,
        "jacoby": settings.jacoby,
        "max_cube": settings.max_cube,
    }


def settings_from_json(data: Mapping[str, object]) -> MatchSettings:
    """Read the rules of a session from a header's ``settings``.

    :raises InvalidRecordError: If a field is missing or of the wrong type.
    """
    length, crawford = data.get("length"), data.get("crawford")
    jacoby, max_cube = data.get("jacoby"), data.get("max_cube")
    if (
        not (length is None or _is_int(length))
        or not isinstance(crawford, bool)
        or not isinstance(jacoby, bool)
        or not _is_int(max_cube)
    ):
        msg = "the settings of the record are not length, crawford, jacoby and max_cube"
        raise InvalidRecordError(msg)
    assert isinstance(max_cube, int)  # noqa: S101 - narrowed above for the type checker
    return MatchSettings(
        length=length if isinstance(length, int) else None,
        crawford=crawford,
        jacoby=jacoby,
        max_cube=max_cube,
    )


def _is_int(value: object) -> bool:
    """Whether ``value`` is a whole number and not a boolean."""
    return isinstance(value, int) and not isinstance(value, bool)


_SIDE_COMMANDS: Final[Mapping[str, type]] = {
    "OfferDouble": OfferDouble,
    "TakeDouble": TakeDouble,
    "DropDouble": DropDouble,
    "AcceptResignation": AcceptResignation,
    "RejectResignation": RejectResignation,
}
"""The commands that hold nothing but the side that sends them."""


def command_to_json(command: Command) -> Line:
    """Return an engine command as a JSON object.

    Only the commands a game's loop makes are written: the opening roll, a roll, a
    play, a double and the answers to a double and a resignation.

    :raises InvalidRecordError: If the command is of another kind.
    """
    match command:
        case StartGame(opening=dice):
            return {"type": "StartGame", "dice": [dice.first, dice.second]}
        case Roll(side=side, dice=dice):
            return {
                "type": "Roll",
                "side": side.value,
                "dice": [dice.first, dice.second],
            }
        case SubmitPlay(side=side, play_id=play_id):
            return {"type": "SubmitPlay", "side": side.value, "play_id": int(play_id)}
        case (
            OfferDouble(side=side)
            | TakeDouble(side=side)
            | DropDouble(side=side)
            | AcceptResignation(side=side)
            | RejectResignation(side=side)
        ):
            return {"type": type(command).__name__, "side": side.value}
        case _:
            msg = f"a {type(command).__name__} is not a command a game's loop makes"
            raise InvalidRecordError(msg)


def command_from_json(data: Mapping[str, object]) -> Command:
    """Read an engine command written by :func:`command_to_json`.

    :raises InvalidRecordError: If the object is not such a command.
    """
    name = data.get("type")
    try:
        if name == "StartGame":
            return StartGame(opening=_dice(data))
        side = Side(data["side"])
        if name == "Roll":
            return Roll(side=side, dice=_dice(data))
        if name == "SubmitPlay":
            play_id = data["play_id"]
            if not _is_int(play_id):
                raise TypeError(play_id)
            assert isinstance(play_id, int)  # noqa: S101 - narrowed for the type checker
            return SubmitPlay(side=side, play_id=PlayId(play_id))
        if isinstance(name, str) and name in _SIDE_COMMANDS:
            command: Command = _SIDE_COMMANDS[name](side=side)
            return command
    except (KeyError, TypeError, ValueError) as error:
        msg = f"a {name!r} command of the record is malformed"
        raise InvalidRecordError(msg) from error
    msg = f"the record holds a command of an unknown type, {name!r}"
    raise InvalidRecordError(msg)


def _dice(data: Mapping[str, object]) -> Dice:
    """Read the ``dice`` of a command: two faces."""
    pair = data["dice"]
    if not isinstance(pair, list) or len(pair) != 2:  # noqa: PLR2004
        raise TypeError(pair)
    first, second = pair
    return Dice(first, second)


class GameTape:
    """Records one game or match: the lines of its session, written when it ends.

    It is the :class:`~backgammon_ai.arena.games.Tape` the games' loop feeds. Each
    step's LLM calls come from the collector the bots report to; ``finish`` hands the
    whole session to the sink.

    :param session: What the ``session`` line holds: ``index``, ``white``, ``black``,
        ``seed`` and anything else that names it.
    :param collector: Where the bots' calls are held for the step that made them.
    :param sink: Takes the lines of the finished session.
    :param spent: Gives the run's spend so far, for the ``end`` line; ``None`` if the
        run has no ledger.
    """

    __slots__ = ("_collector", "_lines", "_sink", "_spent", "_steps", "_won")

    def __init__(
        self,
        session: Mapping[str, object],
        *,
        collector: CallCollector,
        sink: Callable[[list[Line]], None],
        spent: Callable[[], float | None] = lambda: None,
    ) -> None:
        """Start the session's lines with its ``session`` line."""
        self._lines: list[Line] = [{"type": "session", **session}]
        self._collector = collector
        self._sink = sink
        self._spent = spent
        self._steps = 0
        self._won = 0

    def step(
        self,
        request: DecisionRequest | None,
        decision: Decision | None,
        command: Command,
        events: Sequence[Event],
    ) -> None:
        """Record a step, and the game it ended, if it ended one."""
        play = None
        if (
            request is not None
            and decision is not None
            and decision.play_id is not None
        ):
            play = play_notation(request.plays[decision.play_id])
        self._lines.append(
            {
                "type": "step",
                "n": self._steps,
                "side": None if request is None else request.side.value,
                "kind": _STEP_KINDS if request is None else request.kind.value,
                "forced": request is not None and forced_decision(request) is not None,
                "command": command_to_json(command),
                "notation": play,
                "calls": [call.to_json() for call in self._collector.drain()],
            }
        )
        self._steps += 1
        for event in events:
            if isinstance(event, GameWon):
                self._lines.append(
                    {
                        "type": "won",
                        "game": self._won,
                        "winner": event.winner.value,
                        "level": event.level.value,
                        "points": event.points,
                    }
                )
                self._won += 1

    def finish(self, *, complete: bool) -> None:
        """Close the session with its ``end`` line, and hand its lines to the sink."""
        spent = self._spent()
        self._lines.append(
            {
                "type": "end",
                "complete": complete,
                "spent_usd": None if spent is None else round(spent, 6),
            }
        )
        self._sink(self._lines)


class RecordWriter:
    """Writes the sessions of a series or a pair to numbered gzip files.

    Files are ``STEM-001.jsonl.gz``, ``STEM-002.jsonl.gz`` and so on, each starting
    with the header. A file is opened when its first session is written, and closed
    after the session that makes it ``max_bytes`` long. It is safe to share between
    threads.

    :param directory: The folder; made when the first file is opened.
    :param stem: The files' name before the part number.
    :param header: What the header holds beside ``type``, ``format`` and ``part``.
    :param max_bytes: How long a file may grow before the next one starts.
    """

    __slots__ = (
        "_file",
        "_header",
        "_lock",
        "_max_bytes",
        "_part",
        "_raw",
        "_text",
        "directory",
        "paths",
        "stem",
    )

    def __init__(
        self,
        directory: Path,
        stem: str,
        header: Mapping[str, object],
        *,
        max_bytes: int = MAX_FILE_BYTES,
    ) -> None:
        """Keep where and what to write; nothing is opened yet."""
        self.directory = directory
        self.stem = stem
        self.paths: list[Path] = []
        self._header = dict(header)
        self._max_bytes = max_bytes
        self._part = 0
        self._file: gzip.GzipFile | None = None
        self._raw: io.BufferedWriter | None = None
        self._text: io.TextIOWrapper | None = None
        self._lock = threading.Lock()

    def write(self, lines: Sequence[Line]) -> None:
        """Write one session's lines, then roll to a new file if this one is full."""
        with self._lock:
            text = self._text or self._open()
            for line in lines:
                text.write(json.dumps(line, separators=(",", ":")) + "\n")
            text.flush()
            # A sync flush after each session makes what is written readable up to
            # here, so a run that dies keeps its finished games (BG-83).
            assert self._file is not None  # noqa: S101 - opened with the text above
            self._file.flush()
            if self.paths[-1].stat().st_size >= self._max_bytes:
                self._close()

    def close(self) -> None:
        """Close the file in progress, if there is one."""
        with self._lock:
            self._close()

    def _open(self) -> io.TextIOWrapper:
        """Open the next part, and write its header."""
        self._part += 1
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{self.stem}-{self._part:03d}.jsonl.gz"
        self._raw = path.open("wb")
        self._file = gzip.GzipFile(filename="", mode="wb", fileobj=self._raw, mtime=0)
        self._text = io.TextIOWrapper(self._file, encoding="utf-8", newline="\n")
        self.paths.append(path)
        header = {
            "type": "header",
            "format": FORMAT,
            "part": self._part,
            **self._header,
        }
        self._text.write(json.dumps(header, separators=(",", ":")) + "\n")
        return self._text

    def _close(self) -> None:
        """Close the file in progress."""
        if self._text is not None and self._raw is not None:
            self._text.close()
            self._raw.close()
        self._text = self._file = self._raw = None


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordedFile:
    """A record file read back: its header, and its lines after it.

    :param header: The header line.
    :param lines: Every other line, in order.
    """

    header: Mapping[str, object]
    lines: tuple[Mapping[str, object], ...]

    @property
    def settings(self) -> MatchSettings:
        """The rules the header names."""
        settings = self.header.get("settings")
        if not isinstance(settings, dict):
            msg = "the header of the record holds no settings"
            raise InvalidRecordError(msg)
        return settings_from_json(settings)

    def sessions(
        self,
    ) -> Iterator[tuple[Mapping[str, object], tuple[Mapping[str, object], ...]]]:
        """Yield each session: its ``session`` line, and the lines up to its ``end``."""
        current: list[Mapping[str, object]] = []
        for line in self.lines:
            current.append(line)
            if line["type"] == "end":
                yield current[0], tuple(current)
                current = []
        if current:
            msg = "the record ends inside a session"
            raise InvalidRecordError(msg)


def read_record(path: Path) -> RecordedFile:
    """Read a record file, gzipped or not.

    :param path: The ``.jsonl.gz`` file a run wrote.
    :raises InvalidRecordError: If the file cannot be read, is not JSON Lines of
        objects with a ``type``, starts with anything but a header of this format.
    """
    try:
        opener = gzip.open if path.suffix == ".gz" else open
        with opener(path, "rt", encoding="utf-8") as stream:
            lines = [json.loads(text) for text in stream if text.strip()]
    except (OSError, ValueError) as error:
        msg = f"cannot read the record {path}: {type(error).__name__}"
        raise InvalidRecordError(msg) from error
    if not lines or not all(
        isinstance(line, dict) and "type" in line for line in lines
    ):
        msg = f"the record {path} is not JSON Lines of objects with a type"
        raise InvalidRecordError(msg)
    header, *rest = lines
    if header["type"] != "header" or header.get("format") != FORMAT:
        msg = f"the record {path} does not start with a header of format {FORMAT}"
        raise InvalidRecordError(msg)
    return RecordedFile(header=header, lines=tuple(rest))


@dataclass(frozen=True, slots=True, kw_only=True)
class Replay:
    """What replaying a session found.

    :param state: The match after its last step: the final position.
    :param won: How each game was won, as the match decider decided it.
    """

    state: MatchState
    won: tuple[GameWon, ...]


def replay_session(
    settings: MatchSettings, lines: Iterable[Mapping[str, object]]
) -> Replay:
    """Rebuild a session from its steps with the match decider.

    :param settings: The rules of the session.
    :param lines: The session's lines; only the ``step`` lines are used.
    :return: The final state and the games won.
    :raises InvalidRecordError: If a command is malformed.
    """
    decider, state = _start(settings)
    won: list[GameWon] = []
    for line in lines:
        if line["type"] != "step":
            continue
        command = line.get("command")
        if not isinstance(command, dict):
            msg = "a step of the record holds no command"
            raise InvalidRecordError(msg)
        events = decider.decide(state, command_from_json(command))
        state = decider.fold(events, state)
        won.extend(event for event in events if isinstance(event, GameWon))
    return Replay(state=state, won=tuple(won))


def _start(settings: MatchSettings) -> tuple[MatchDecider, MatchState]:
    """Return a decider, and a session of ``settings`` that has just been created."""
    decider = MatchDecider()
    create = CreateMatch(
        settings=settings, white=SeatId("white"), black=SeatId("black")
    )
    (created,) = decider.decide(None, create)
    return decider, decider.evolve(None, created)


def walk_session(
    settings: MatchSettings, lines: Iterable[Mapping[str, object]]
) -> Iterator[tuple[Mapping[str, object], MatchState]]:
    """Replay a session step by step, yielding each step with the match before it.

    The step's command runs once the caller asks for the next step, so the state
    yielded is the one the step's seat decided on (BG-83: the judge rebuilds each
    decision's position this way).

    :param settings: The rules of the session.
    :param lines: The session's lines; only the ``step`` lines are used.
    :return: Each ``step`` line, with the match as it stood before its command.
    :raises InvalidRecordError: If a step holds no command, or one the engine refuses.
    """
    decider, state = _start(settings)
    for line in lines:
        if line["type"] != "step":
            continue
        command = line.get("command")
        if not isinstance(command, dict):
            msg = "a step of the record holds no command"
            raise InvalidRecordError(msg)
        yield line, state
        state = decider.fold(decider.decide(state, command_from_json(command)), state)


def check_session(
    settings: MatchSettings, lines: Iterable[Mapping[str, object]]
) -> Replay:
    """Replay a session and check that it ends as its ``won`` lines say.

    :param settings: The rules of the session.
    :param lines: The session's lines.
    :return: What the replay found.
    :raises InvalidRecordError: If the games the engine decides are not the ``won``
        lines, in winner, level and points.
    """
    recorded = list(lines)
    replay = replay_session(settings, recorded)
    expected = [
        (line["winner"], line["level"], line["points"])
        for line in recorded
        if line["type"] == "won"
    ]
    found = [(game.winner.value, game.level.value, game.points) for game in replay.won]
    if expected != found:
        msg = (
            f"the record says {len(expected)} games were won as {expected}, but "
            f"replaying it with the engine finds {len(found)} won as {found}"
        )
        raise InvalidRecordError(msg)
    return replay
