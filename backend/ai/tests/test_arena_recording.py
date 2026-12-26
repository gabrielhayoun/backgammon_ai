"""Recording: the tape, the writer, the reader, and replaying a game with the engine."""

import contextlib
import dataclasses
import gzip
import json
import random
import threading
from collections.abc import Sequence
from pathlib import Path

import pytest

from backgammon_ai.arena.games import (
    ARENA_SETTINGS,
    Series,
    bot_source,
    dice_roller,
    dice_source,
    play_game,
    play_series,
)
from backgammon_ai.arena.matches import MatchSeries, play_unit
from backgammon_ai.arena.recording import (
    FORMAT,
    CallCollector,
    CallRecord,
    GameTape,
    InvalidRecordError,
    RecordedFile,
    RecordWriter,
    check_session,
    command_from_json,
    command_to_json,
    read_record,
    replay_session,
    settings_from_json,
    settings_to_json,
    walk_session,
)
from backgammon_ai.arena.seats import PolicySeat, Seat
from backgammon_ai.decisions import Decision, DecisionRequest
from backgammon_ai.policies import RandomPolicy
from backgammon_engine import (
    AcceptResignation,
    Command,
    Dice,
    DropDouble,
    Event,
    Forfeit,
    MatchSettings,
    MatchState,
    OfferDouble,
    PlayId,
    RejectResignation,
    Roll,
    Side,
    StartGame,
    SubmitPlay,
    TakeDouble,
)

type Line = dict[str, object]

CALL = CallRecord(
    model="gpt-6-luna",
    effort="low",
    latency=1.23456,
    input_tokens=400,
    output_tokens=180,
    cache_write_tokens=0,
    cache_read_tokens=800,
    cost_usd=0.000123456789,
    spent_usd=0.0123456789,
    play_id=3,
    comment="Making my bar point.",
    fallback=None,
)
MATCH_SETTINGS = MatchSettings(length=3, crawford=True, jacoby=False, max_cube=8)


class Reporting(Seat):
    """A random seat that reports one LLM call to the collector for each decision."""

    def __init__(self, seed: int, collector: CallCollector) -> None:
        """Seat a random policy."""
        self.seat = PolicySeat(RandomPolicy(random.Random(seed)))  # noqa: S311
        self.collector = collector

    def decide(self, request: DecisionRequest) -> Decision:
        """Decide as the random policy does, and report a call."""
        self.collector.add(CALL)
        return self.seat.decide(request)


class Final:
    """An observer that keeps the state the game ended in."""

    def __init__(self) -> None:
        """Start with no state."""
        self.state: MatchState | None = None

    def game_started(self, index: int, first: Side) -> None:
        """Ignore the start."""

    def events_recorded(
        self,
        events: Sequence[Event],  # noqa: ARG002 - the protocol's
        state: MatchState,
    ) -> None:
        """Keep the state."""
        self.state = state


def seats(collector: CallCollector | None = None) -> tuple[Seat, Seat]:
    """Return two random seats; with a collector, they report calls."""
    if collector is None:
        return (
            PolicySeat(RandomPolicy(bot_source(5, 1))),
            PolicySeat(RandomPolicy(bot_source(5, 2))),
        )
    return Reporting(1, collector), Reporting(2, collector)


def record_game(
    collector: CallCollector | None = None,
) -> tuple[list[Line], MatchState | None]:
    """Play one money game with a tape; return its lines and its final state."""
    sunk: list[list[Line]] = []
    tape = GameTape(
        {"index": 0, "white": "a", "black": "b", "seed": 5},
        collector=collector or CallCollector(),
        sink=sunk.append,
        spent=lambda: 0.5,
    )
    white, black = seats(collector)
    final = Final()
    play_game(
        white,
        black,
        roll=dice_roller(dice_source(5, 0)),
        observer=final,
        tape=tape,
    )
    tape.finish(complete=True)
    return sunk[0], final.state


@pytest.mark.parametrize(
    "command",
    [
        StartGame(opening=Dice(3, 1)),
        Roll(side=Side.BLACK, dice=Dice(6, 6)),
        SubmitPlay(side=Side.WHITE, play_id=PlayId(7)),
        OfferDouble(side=Side.WHITE),
        TakeDouble(side=Side.BLACK),
        DropDouble(side=Side.BLACK),
        AcceptResignation(side=Side.WHITE),
        RejectResignation(side=Side.WHITE),
    ],
)
def test_a_command_survives_a_round_trip_through_json(command: Command) -> None:
    data = json.loads(json.dumps(command_to_json(command)))

    assert command_from_json(data) == command


def test_a_command_a_game_never_makes_is_not_written() -> None:
    with pytest.raises(InvalidRecordError, match="Forfeit"):
        command_to_json(Forfeit(side=Side.WHITE))


@pytest.mark.parametrize(
    "data",
    [
        {"type": "Teleport", "side": "white"},
        {"type": "Roll", "side": "grey", "dice": [1, 2]},
        {"type": "Roll", "side": "white", "dice": [1, 7]},
        {"type": "Roll", "side": "white", "dice": [1]},
        {"type": "Roll", "side": "white"},
        {"type": "SubmitPlay", "side": "white", "play_id": "3"},
        {"type": "SubmitPlay", "side": "white", "play_id": True},
        {"type": "StartGame"},
    ],
)
def test_a_malformed_command_is_refused(data: dict[str, object]) -> None:
    with pytest.raises(InvalidRecordError):
        command_from_json(data)


def test_settings_survive_a_round_trip_and_malformed_ones_are_refused() -> None:
    assert settings_from_json(settings_to_json(MATCH_SETTINGS)) == MATCH_SETTINGS
    assert settings_from_json(settings_to_json(ARENA_SETTINGS)) == ARENA_SETTINGS
    for bad in [{}, {**settings_to_json(MATCH_SETTINGS), "max_cube": "8"}]:
        with pytest.raises(InvalidRecordError, match="settings"):
            settings_from_json(bad)


def test_a_call_is_written_with_rounded_numbers_and_the_model_asked_if_other() -> None:
    line = CALL.to_json()

    assert (line["latency"], line["cost_usd"], line["spent_usd"]) == (
        1.235,
        0.00012346,
        0.012346,
    )
    assert "requested" not in line
    other = dataclasses.replace(CALL, requested="gpt-6.3-astra")

    assert other.to_json()["requested"] == "gpt-6.3-astra"


def test_a_call_that_came_back_with_nothing_has_no_numbers() -> None:
    call = CallRecord(
        model="gpt-6-luna",
        effort="low",
        latency=None,
        input_tokens=0,
        output_tokens=0,
        cache_write_tokens=0,
        cache_read_tokens=0,
        cost_usd=None,
        spent_usd=None,
        play_id=None,
        comment=None,
        fallback="timeout",
        requested="gpt-6.3-astra",
    )

    line = call.to_json()

    assert (line["latency"], line["cost_usd"], line["spent_usd"]) == (None, None, None)
    assert (line["fallback"], line["requested"]) == ("timeout", "gpt-6.3-astra")


def test_the_collector_holds_calls_until_drained_and_adds_their_cost() -> None:
    collector = CallCollector()
    collector.add(CALL)
    collector.add(CALL)

    assert collector.cost_usd == pytest.approx(2 * 0.000123456789)
    assert collector.drain() == [CALL, CALL]
    assert collector.drain() == []


def test_a_recorded_game_has_a_session_steps_a_win_and_an_end() -> None:
    lines, _ = record_game()

    assert lines[0] == {
        "type": "session",
        "index": 0,
        "white": "a",
        "black": "b",
        "seed": 5,
    }
    kinds = [line["type"] for line in lines]
    assert set(kinds[1:-2]) <= {"step", "won"}
    assert kinds.count("won") == 1
    assert kinds[-1] == "end"
    assert lines[-1] == {"type": "end", "complete": True, "spent_usd": 0.5}
    steps = [line for line in lines if line["type"] == "step"]
    assert [step["n"] for step in steps] == list(range(len(steps)))
    assert steps[0]["kind"] == "opening"
    assert steps[0]["side"] is None
    assert steps[0]["command"]["type"] == "StartGame"  # type: ignore[index]
    plays = [step for step in steps if step["notation"] is not None]
    assert plays
    assert all(step["kind"] == "play" for step in plays)
    forced = [step for step in steps if step["forced"]]
    assert forced
    won = next(line for line in lines if line["type"] == "won")
    assert won["game"] == 0
    assert won["level"] in {"single", "gammon", "backgammon"}


def test_each_decision_carries_the_calls_its_seat_made_and_forced_ones_none() -> None:
    lines, _ = record_game(CallCollector())

    steps = [line for line in lines if line["type"] == "step"]
    asked = [step for step in steps if not step["forced"] and step["side"] is not None]
    assert asked
    assert all(step["calls"] == [CALL.to_json()] for step in asked)
    assert all(step["calls"] == [] for step in steps if step["forced"])


def test_replaying_a_record_rebuilds_the_final_position() -> None:
    lines, final = record_game()

    replay = check_session(ARENA_SETTINGS, lines)

    assert replay.state == final
    assert len(replay.won) == 1


def test_a_record_that_says_another_result_does_not_check() -> None:
    lines, _ = record_game()
    tampered = [dict(line) for line in lines]
    won = next(line for line in tampered if line["type"] == "won")
    won["points"] = 99

    with pytest.raises(InvalidRecordError, match="replaying it with the engine"):
        check_session(ARENA_SETTINGS, tampered)


def test_a_step_without_a_command_cannot_be_replayed() -> None:
    with pytest.raises(InvalidRecordError, match="no command"):
        replay_session(ARENA_SETTINGS, [{"type": "step", "command": None}])


def test_a_match_is_recorded_game_by_game_and_replays_to_its_score() -> None:
    sunk: list[list[Line]] = []
    collector = CallCollector()
    series = MatchSeries(matches=1, seed=9, settings=MATCH_SETTINGS)

    def make(_unit: int) -> tuple[Seat, Seat]:
        return seats()

    def tape(index: int) -> GameTape:
        return GameTape({"index": index}, collector=collector, sink=sunk.append)

    (record,) = play_unit(make, series, 0, tapes=tape)

    (lines,) = sunk
    wins = [line for line in lines if line["type"] == "won"]
    assert [win["game"] for win in wins] == list(range(len(record.games)))
    replay = check_session(MATCH_SETTINGS, lines)
    assert len(replay.won) == len(record.games)
    assert replay.state.score.white + replay.state.score.black == sum(
        game.points for game in record.games
    )


def test_a_series_asks_for_a_tape_per_game_and_stops_when_more_says_no() -> None:
    indices: list[int] = []
    sunk: list[list[Line]] = []

    def tapes(index: int) -> GameTape:
        indices.append(index)
        return GameTape({"index": index}, collector=CallCollector(), sink=sunk.append)

    first, second = seats()
    played = iter([True, True, False])
    records = list(
        play_series(
            first,
            second,
            Series(games=5, seed=5),
            tapes=tapes,
            more=lambda: next(played),
        )
    )

    assert len(records) == 2
    assert indices == [0, 1]
    assert [lines[-1]["complete"] for lines in sunk] == [True, True]


def test_a_game_stopped_midway_is_written_as_incomplete() -> None:
    sunk: list[list[Line]] = []

    class Stop(Exception):  # noqa: N818 - a test's own stop signal
        """The spend guard's stand-in."""

    class Stopping(Seat):
        def decide(self, request: DecisionRequest) -> Decision:  # noqa: ARG002
            raise Stop

    def tapes(index: int) -> GameTape:
        return GameTape({"index": index}, collector=CallCollector(), sink=sunk.append)

    with pytest.raises(Stop):
        list(play_series(Stopping(), Stopping(), Series(games=1, seed=5), tapes=tapes))

    (lines,) = sunk
    assert lines[-1] == {"type": "end", "complete": False, "spent_usd": None}


def read_lines(path: Path) -> list[Line]:
    """Read a gzipped record's lines as the raw JSON they are."""
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return [json.loads(text) for text in stream]


def test_the_writer_numbers_its_files_and_starts_each_with_the_header(
    tmp_path: Path,
) -> None:
    writer = RecordWriter(tmp_path / "out", "a-vs-b", {"bots": ["a", "b"]}, max_bytes=1)
    session: list[Line] = [{"type": "session", "index": 0}, {"type": "end"}]

    writer.write(session)
    writer.write(session)
    writer.close()
    writer.close()

    names = [path.name for path in writer.paths]
    assert names[0] == "a-vs-b-001.jsonl.gz"
    assert len(names) >= 2
    for number, path in enumerate(writer.paths, start=1):
        first, *rest = read_lines(path)
        assert first == {
            "type": "header",
            "format": FORMAT,
            "part": number,
            "bots": ["a", "b"],
        }
        assert rest[0]["type"] == "session"


def test_a_session_written_is_readable_before_the_file_is_closed(
    tmp_path: Path,
) -> None:
    writer = RecordWriter(tmp_path / "out", "a-vs-b", {"bots": ["a", "b"]})
    writer.write([{"type": "session", "index": 0}, {"type": "end"}])

    # The run dies here: the gzip stream has no end marker, but holds the session.
    with gzip.open(writer.paths[0], "rb") as stream:
        lines: list[bytes] = []
        with contextlib.suppress(EOFError):
            lines.extend(stream)
    writer.close()

    assert [json.loads(line)["type"] for line in lines] == ["header", "session", "end"]


def test_a_file_is_closed_after_the_game_that_makes_it_too_long(tmp_path: Path) -> None:
    writer = RecordWriter(tmp_path, "x", {}, max_bytes=10_000_000)
    big: list[Line] = [{"type": "session", "pad": "x" * 100}] * 50
    writer.write(big)
    writer.write(big)
    writer.close()

    assert len(writer.paths) == 1
    small = RecordWriter(tmp_path / "small", "x", {}, max_bytes=1)
    small.write(big)
    small.write(big)
    small.close()
    assert len(small.paths) == 2


def test_the_writer_makes_no_file_until_a_session_is_written(tmp_path: Path) -> None:
    writer = RecordWriter(tmp_path / "never", "x", {})
    writer.close()

    assert writer.paths == []
    assert not (tmp_path / "never").exists()


def test_a_record_is_the_same_bytes_every_time_it_is_written(tmp_path: Path) -> None:
    lines, _ = record_game()
    blobs = []
    for name in ("one", "two"):
        writer = RecordWriter(tmp_path / name, "g", {"seed": 5})
        writer.write(lines)
        writer.close()
        blobs.append(writer.paths[0].read_bytes())

    assert blobs[0] == blobs[1]


def test_threads_writing_together_leave_whole_sessions(tmp_path: Path) -> None:
    writer = RecordWriter(tmp_path, "t", {})

    def write(thread: int) -> None:
        for index in range(20):
            writer.write(
                [{"type": "session", "t": thread, "i": index}, {"type": "end"}]
            )

    threads = [threading.Thread(target=write, args=(n,)) for n in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    writer.close()

    lines = [line for path in writer.paths for line in read_lines(path)]
    assert [line["type"] for line in lines].count("session") == 80
    types = [line["type"] for line in lines if line["type"] != "header"]
    assert types == ["session", "end"] * 80


def test_a_record_file_reads_back_with_its_sessions_and_settings(
    tmp_path: Path,
) -> None:
    lines, final = record_game()
    header = {"settings": settings_to_json(ARENA_SETTINGS), "bots": ["a", "b"]}
    writer = RecordWriter(tmp_path, "g", header)
    writer.write(lines)
    writer.close()

    recorded = read_record(writer.paths[0])

    assert recorded.settings == ARENA_SETTINGS
    ((session, session_lines),) = recorded.sessions()
    assert session["white"] == "a"
    assert check_session(recorded.settings, session_lines).state == final


def test_a_plain_json_lines_file_reads_too(tmp_path: Path) -> None:
    path = tmp_path / "plain.jsonl"
    path.write_text(
        '{"type":"header","format":1}\n\n{"type":"end"}\n', encoding="utf-8"
    )

    assert read_record(path).lines == ({"type": "end"},)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "not json\n",
        "[1, 2]\n",
        '{"no": "type"}\n',
        '{"type": "end"}\n',
        '{"type": "header", "format": 99}\n',
    ],
)
def test_a_file_that_is_not_a_record_is_refused(tmp_path: Path, text: str) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text(text, encoding="utf-8")

    with pytest.raises(InvalidRecordError, match=str(path.name)):
        read_record(path)


def test_a_missing_file_is_refused_by_name(tmp_path: Path) -> None:
    with pytest.raises(InvalidRecordError, match="cannot read"):
        read_record(tmp_path / "absent.jsonl.gz")


def test_a_record_that_ends_inside_a_session_or_lacks_settings_is_refused() -> None:
    cut = RecordedFile(header={"format": 1}, lines=({"type": "session"},))

    with pytest.raises(InvalidRecordError, match="inside a session"):
        list(cut.sessions())
    with pytest.raises(InvalidRecordError, match="no settings"):
        _ = cut.settings


def test_a_call_reads_back_from_its_json_as_it_was_written() -> None:
    other = dataclasses.replace(CALL, requested="gpt-6.3-astra", latency=1.235)

    assert CallRecord.from_json(other.to_json()) == dataclasses.replace(
        other, cost_usd=0.00012346, spent_usd=0.012346
    )


def test_a_call_that_came_back_with_nothing_reads_back_with_nothing() -> None:
    nothing = dataclasses.replace(
        CALL, latency=None, cost_usd=None, spent_usd=None, play_id=None, comment=None
    )

    assert CallRecord.from_json(nothing.to_json()) == nothing


def test_whole_numbers_stand_for_the_numbers_of_a_call() -> None:
    line = {**CALL.to_json(), "latency": 2, "cost_usd": 0}

    call = CallRecord.from_json(line)

    assert (call.latency, call.cost_usd) == (2.0, 0.0)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"model": None}, "model is not a text"),
        ({"input_tokens": "12"}, "input_tokens is not a whole number"),
        ({"input_tokens": True}, "input_tokens is not a whole number"),
        ({"latency": "fast"}, "latency is not a number"),
        ({"cost_usd": True}, "cost_usd is not a number"),
        ({"comment": 7}, "comment is not a text"),
    ],
)
def test_a_malformed_call_is_refused(change: dict[str, object], message: str) -> None:
    with pytest.raises(InvalidRecordError, match=message):
        CallRecord.from_json({**CALL.to_json(), **change})


def test_a_call_with_a_missing_field_is_refused() -> None:
    line = CALL.to_json()
    del line["effort"]

    with pytest.raises(InvalidRecordError, match="malformed"):
        CallRecord.from_json(line)


def test_walking_a_session_gives_each_step_the_match_before_it() -> None:
    lines, final = record_game()

    walked = list(walk_session(ARENA_SETTINGS, lines))

    steps = [line for line in lines if line["type"] == "step"]
    assert [line for line, _ in walked] == steps
    assert walked[0][1].game is None
    assert walked[0][0]["kind"] == "opening"
    last_line, last_state = walked[-1]
    assert last_state.game is not None
    assert last_state.game.turn.value == last_line["side"]
    assert final is not None
    assert final.phase.name == "GAME_OVER"


def test_walking_a_step_without_a_command_is_refused() -> None:
    with pytest.raises(InvalidRecordError, match="no command"):
        list(walk_session(ARENA_SETTINGS, [{"type": "step", "command": None}]))
