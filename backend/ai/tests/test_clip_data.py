"""The clip converter (BG-89): a recorded game as positions, moves and captions."""

import json
import random
from pathlib import Path

import clip_data
import pytest

from backgammon_ai.arena.games import (
    bot_source,
    dice_roller,
    dice_source,
    play_game,
)
from backgammon_ai.arena.recording import (
    CallCollector,
    CallRecord,
    GameTape,
    RecordWriter,
    read_record,
    replay_session,
)
from backgammon_ai.arena.seats import PolicySeat, Seat
from backgammon_ai.decisions import Decision, DecisionKind, DecisionRequest
from backgammon_ai.policies import RandomPolicy
from backgammon_engine import MatchState, Side

type Line = dict[str, object]

COMMENT = "Making my bar point, and the 6 is a builder."


def call(comment: str | None, fallback: str | None = None) -> CallRecord:
    """Return an LLM call that said something, or fell back."""
    return CallRecord(
        model="claude-opus-5-5",
        effort="medium",
        latency=1.0,
        input_tokens=1,
        output_tokens=1,
        cache_write_tokens=0,
        cache_read_tokens=0,
        cost_usd=0.01,
        spent_usd=0.01,
        play_id=None,
        comment=comment,
        fallback=fallback,
    )


class Talking(Seat):
    """A random seat that reports a call with a comment for each play it makes."""

    def __init__(
        self, seed: int, collector: CallCollector, comment: str | None
    ) -> None:
        """Seat a random policy."""
        self.seat = PolicySeat(RandomPolicy(random.Random(seed)))  # noqa: S311
        self.collector = collector
        self.comment = comment

    def decide(self, request: DecisionRequest) -> Decision:
        """Decide as the random policy does; a play also reports its call."""
        if request.kind is DecisionKind.PLAY:
            self.collector.add(call(self.comment))
        return self.seat.decide(request)


def record(folder: Path, *, white_says: str | None = COMMENT) -> Path:
    """Record one game of two random policies, White's plays commented."""
    collector = CallCollector()
    writer = RecordWriter(
        folder,
        "claude-opus-5-5-vs-random",
        {
            "kind": "series",
            "bots": ["claude-opus-5-5", "random"],
            "seed": 5,
            "duplicate": False,
            "settings": {
                "length": None,
                "crawford": False,
                "jacoby": False,
                "max_cube": 1,
            },
        },
    )
    tape = GameTape(
        {"index": 0, "white": "claude-opus-5-5", "black": "random", "seed": 5},
        collector=collector,
        sink=writer.write,
    )
    white = Talking(1, collector, white_says)
    black = PolicySeat(RandomPolicy(bot_source(5, 2)))
    play_game(
        white,
        black,
        roll=dice_roller(dice_source(5, 0)),
        tape=tape,
    )
    tape.finish(complete=True)
    writer.close()
    return writer.paths[0]


@pytest.fixture(scope="module")
def recorded(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A recorded game: Claude Opus (White) against the random bot."""
    return record(tmp_path_factory.mktemp("records"))


def steps_of(path: Path) -> list[Line]:
    """Return the step lines of the record's first game."""
    _, lines = next(iter(read_record(path).sessions()))
    return [dict(line) for line in lines if line["type"] == "step"]


def final_board(path: Path) -> dict[str, list[int]]:
    """Return the position after the last step of the first game."""
    settings = read_record(path).settings
    _, lines = next(iter(read_record(path).sessions()))
    state: MatchState = replay_session(settings, lines).state
    assert state.game is not None
    return {
        "white": list(state.game.board.white),
        "black": list(state.game.board.black),
    }


def test_a_whole_game_becomes_frames_that_start_at_the_opening(recorded: Path) -> None:
    clip = clip_data.build_clip(recorded, 0, max_ms=10**9)

    first, *_ = clip["frames"]
    assert clip["format"] == clip_data.FORMAT
    assert clip["players"]["white"]["name"] == "Claude Opus 5.5"
    assert clip["players"]["black"]["name"] == "Random bot"
    assert clip["title"] == "Claude Opus 5.5 vs Random bot"
    assert first["kind"] == "start"
    assert first["position"]["white"][24] == 2
    assert first["dice"] is None
    assert clip["result"] is not None
    assert clip["result"]["winner"] in {"white", "black"}
    assert clip["complete"] is True


def test_every_checker_move_is_a_frame_with_its_position(recorded: Path) -> None:
    clip = clip_data.build_clip(recorded, 0, max_ms=10**9)

    moves = [frame for frame in clip["frames"] if frame["kind"] == "move"]
    assert moves
    for frame in moves:
        assert frame["move"] is not None
        assert frame["dice"] is not None
        assert frame["move"]["end"] < frame["move"]["start"]
        assert frame["dice"]["values"]
    # A frame holds 15 checkers of each side: moved, hit and borne off.
    for frame in clip["frames"]:
        assert sum(frame["position"]["white"]) == 15
        assert sum(frame["position"]["black"]) == 15


def test_the_last_frame_of_a_game_is_the_position_the_game_ended_in(
    recorded: Path,
) -> None:
    clip = clip_data.build_clip(recorded, 0, max_ms=10**9)

    assert clip["frames"][-1]["position"] == final_board(recorded)


def test_a_roll_shows_its_dice_for_the_side_that_rolled(recorded: Path) -> None:
    clip = clip_data.build_clip(recorded, 0, max_ms=10**9)

    rolls = [frame for frame in clip["frames"] if frame["kind"] in {"roll", "pass"}]
    assert rolls
    steps = {str(step["n"]): step for step in steps_of(recorded)}
    for frame in rolls:
        command = steps[str(frame["step"])]["command"]
        assert isinstance(command, dict)
        assert frame["dice"] is not None
        assert frame["dice"]["values"] == command["dice"]
        assert frame["dice"]["roller"] == frame["side"]


def test_a_roll_that_cannot_be_played_is_a_pass_that_changes_nothing(
    recorded: Path,
) -> None:
    clip = clip_data.build_clip(recorded, 0, max_ms=10**9)

    frames = clip["frames"]
    passes = [index for index, frame in enumerate(frames) if frame["kind"] == "pass"]
    assert passes
    for index in passes:
        assert frames[index]["position"] == frames[index - 1]["position"]
        assert frames[index]["notation"] == "No legal move"
        assert frames[index]["dice"] is not None


def test_a_play_carries_its_notation_and_the_models_comment(recorded: Path) -> None:
    clip = clip_data.build_clip(recorded, 0, max_ms=10**9)

    by_step = {
        frame["step"]: frame for frame in clip["frames"] if frame["kind"] == "move"
    }
    white = next(frame for frame in by_step.values() if frame["side"] == "white")
    black = next(frame for frame in by_step.values() if frame["side"] == "black")
    assert white["comment"] == COMMENT
    assert white["speaker"] == "Claude Opus 5.5"
    assert white["notation"]
    assert black["comment"] is None
    assert black["notation"]


def test_a_stretch_starts_from_the_position_before_its_first_step(
    recorded: Path,
) -> None:
    whole = clip_data.build_clip(recorded, 0, max_ms=10**9)
    stretch = clip_data.build_clip(recorded, 0, steps=(10, 13), max_ms=10**9)

    first, *rest = stretch["frames"]
    assert first["kind"] == "start"
    # The start is the last position before step 10: the frame that closes step 9.
    before = [frame for frame in whole["frames"] if frame["step"] < 10][-1]
    assert first["position"] == before["position"]
    assert {frame["step"] for frame in rest} <= {10, 11, 12, 13}
    assert stretch["complete"] is False
    assert stretch["source"]["steps"] == [10, 13]


def test_a_stretch_that_ends_with_the_game_is_complete(recorded: Path) -> None:
    last = len(steps_of(recorded)) - 1

    clip = clip_data.build_clip(recorded, 0, steps=(last - 2, last), max_ms=10**9)

    assert clip["complete"] is True


def test_a_comment_that_fell_back_is_not_shown(tmp_path: Path) -> None:
    path = record(tmp_path, white_says=None)

    clip = clip_data.build_clip(path, 0, max_ms=10**9)

    assert all(frame["comment"] is None for frame in clip["frames"])


def test_a_clip_longer_than_the_limit_is_refused_and_says_what_to_do(
    recorded: Path,
) -> None:
    with pytest.raises(clip_data.ClipError, match=r"60\.0 s.*MOVES"):
        clip_data.build_clip(recorded, 0)


def test_the_duration_counts_the_title_card_and_the_end_card(recorded: Path) -> None:
    clip = clip_data.build_clip(recorded, 0, steps=(0, 3), max_ms=10**9)

    played = sum(frame["ms"] for frame in clip["frames"])
    assert clip["duration_ms"] == clip_data.TITLE_MS + played + clip_data.END_MS


def test_a_comment_stays_longer_the_longer_it_is() -> None:
    assert clip_data.hold_ms(None) < clip_data.hold_ms("Hit!")
    assert clip_data.hold_ms("Hit!") < clip_data.hold_ms(COMMENT)
    assert clip_data.hold_ms("x" * 10_000) == clip_data.MOST_HOLD_MS


@pytest.mark.parametrize(
    ("text", "expected"),
    [("20-24", (20, 24)), ("7", (7, 7)), (" 3 - 9 ", (3, 9))],
)
def test_a_range_of_steps_is_read(text: str, expected: tuple[int, int]) -> None:
    assert clip_data.parse_steps(text) == expected


@pytest.mark.parametrize("text", ["", "a-b", "9-3", "-2", "1-2-3"])
def test_a_bad_range_is_refused(text: str) -> None:
    with pytest.raises(clip_data.ClipError, match="MOVES"):
        clip_data.parse_steps(text)


def test_a_game_the_record_does_not_hold_is_refused_with_the_ones_it_does(
    recorded: Path,
) -> None:
    with pytest.raises(clip_data.ClipError, match="no game 9"):
        clip_data.build_clip(recorded, 9)


def test_a_range_past_the_end_of_the_game_is_refused(recorded: Path) -> None:
    with pytest.raises(clip_data.ClipError, match="steps 0 to"):
        clip_data.build_clip(recorded, 0, steps=(5, 5000))


def test_the_side_that_talks_is_at_the_bottom_unless_asked_otherwise(
    recorded: Path,
) -> None:
    assert clip_data.build_clip(recorded, 0, steps=(0, 2))["viewer"] == "white"
    clip = clip_data.build_clip(recorded, 0, steps=(0, 2), viewer=Side.BLACK)
    assert clip["viewer"] == "black"


@pytest.mark.parametrize(
    ("bot", "shown"),
    [
        ("claude-opus-5-5", "Claude Opus 5.5"),
        ("claude-fable-5-2", "Claude Fable 5.2"),
        ("td-1ply", "TD-Gammon 1-ply"),
        ("td-0ply", "TD-Gammon 0-ply"),
        ("pubeval", "PubEval"),
        ("random", "Random bot"),
        ("gpt-6-3-astra", "GPT 6.3 Astra"),
        ("td-expert-80-1ply", "TD Expert 80 1-ply"),
        ("mine", "Mine"),
    ],
)
def test_a_bot_is_named_as_a_person_would_name_it(bot: str, shown: str) -> None:
    assert clip_data.player_name(bot) == shown


def test_the_games_and_steps_of_a_record_are_listed(recorded: Path) -> None:
    games = clip_data.describe_games(recorded)
    steps = clip_data.describe_steps(recorded, 0)

    assert "0  Claude Opus 5.5 vs Random bot" in games
    assert "wins" in games
    assert COMMENT[:20] in steps
    assert steps.splitlines()[0].startswith("   0")


def test_the_command_writes_the_json_the_page_reads(
    recorded: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "clip.json"

    status = clip_data.main(
        [
            str(recorded),
            "--game",
            "0",
            "--steps",
            "4-8",
            "--out",
            str(out),
            "--hook",
            "Wow",
        ]
    )

    data = json.loads(out.read_text("utf-8"))
    assert status == 0
    assert data["hook"] == "Wow"
    assert data["frames"][0]["kind"] == "start"
    assert "s" in capsys.readouterr().out


def test_the_command_lists_and_reports_what_it_cannot_do(
    recorded: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert clip_data.main([str(recorded), "--list"]) == 0
    assert "Random bot" in capsys.readouterr().out
    assert clip_data.main([str(recorded), "--game", "0", "--list"]) == 0
    assert "white 6-5  24/18 18/13" in capsys.readouterr().out
    missing = tmp_path / "none.jsonl.gz"

    assert clip_data.main([str(missing), "--game", "0"]) == 2
    assert "clip_data:" in capsys.readouterr().err
    assert clip_data.main([str(recorded), "--game", "0", "--steps", "9-3"]) == 2
    assert clip_data.main([str(recorded)]) == 2
