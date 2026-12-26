"""The script that records the landing page's hero match (BG-76).

The recording is the real server's replay of an exhibition, driven in memory. These
tests play it with the quick TD 0-ply bot on both sides, so that they run in seconds;
the committed recording, TD 2-ply against TD 0-ply, is checked against the protocol.
"""

import json
from pathlib import Path
from typing import Final

import pytest
from record_landing_match import (
    DEFAULT_BLACK,
    DEFAULT_SEED,
    DEFAULT_WHITE,
    MATCH_ID,
    RecordingError,
    agent_for,
    main,
    record,
    render,
)

from backgammon_protocol import MatchReplay
from backgammon_server.application import UserId

QUICK: Final = "bot-td-0ply"
"""The network with no look-ahead: a whole game in a second or two."""

COMMITTED: Final = (
    Path(__file__).parents[3]
    / "frontend"
    / "src"
    / "features"
    / "landing"
    / "landing-match.json"
)


def test_a_seed_names_one_match_down_to_the_byte() -> None:
    first = render(record(seed=5, white=QUICK, black=QUICK))
    again = render(record(seed=5, white=QUICK, black=QUICK))
    other = render(record(seed=6, white=QUICK, black=QUICK))

    assert first == again
    assert first != other


def test_the_recording_is_a_finished_replay_the_protocol_accepts() -> None:
    text = render(record(seed=5, white=QUICK, black=QUICK))

    replay = MatchReplay.model_validate_json(text)

    assert replay.match_id == MATCH_ID
    assert replay.status == "finished"
    assert replay.next_after is None
    assert [frame.seq for frame in replay.frames] == list(range(1, replay.version + 1))
    assert replay.frames[0].event.type == "match_created"
    assert replay.frames[-1].event.type == "match_won"
    assert all(frame.analysis is None for frame in replay.frames)
    assert (replay.seats.white.id, replay.seats.black.id) == (QUICK, QUICK)


def test_the_file_has_one_frame_to_a_line() -> None:
    text = render(record(seed=5, white=QUICK, black=QUICK))

    lines = text.splitlines()

    frames = json.loads(text)["frames"]
    assert len(lines) == len(frames) + 2
    assert lines[0].endswith('"frames":[')
    assert lines[-1] == "]}"
    assert text.endswith("\n")


def test_the_length_of_the_match_is_the_requested_one() -> None:
    replay = record(seed=5, white=QUICK, black=QUICK, length=3)

    assert replay["settings"] == {
        "length": 3,
        "crawford": True,
        "jacoby": False,
        "max_cube": 64,
        "variant": "standard",
    }


def test_only_free_network_bots_can_be_seated() -> None:
    assert agent_for("bot-td-2ply") is not None
    for refused in ("bot-random", "claude-haiku-5-5", "chatgpt", "hot_seat"):
        with pytest.raises(RecordingError, match="not a bot to record"):
            agent_for(refused)


def test_the_arena_s_refusal_is_reported() -> None:
    with pytest.raises(RecordingError, match="refused"):
        record(
            seed=1,
            white=QUICK,
            black=QUICK,
            length=0,
            agents={UserId(QUICK): agent_for(QUICK)},
        )


def test_the_command_line_writes_and_then_checks_the_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "match.json"
    arguments = ["--out", str(out), "--seed", "5", "--white", QUICK, "--black", QUICK]

    assert main([*arguments, "--check"]) == 1  # nothing recorded yet
    assert not out.exists()
    assert main(arguments) == 0
    assert "wrote" in capsys.readouterr().out
    assert main([*arguments, "--check"]) == 0
    out.write_text(out.read_text(encoding="utf-8") + " ", encoding="utf-8")
    assert main([*arguments, "--check"]) == 1


def test_the_command_line_says_which_bot_it_refuses(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    status = main(["--out", str(tmp_path / "x.json"), "--white", "bot-random"])

    assert status == 2
    assert "bot-random: not a bot to record" in capsys.readouterr().err


def test_the_committed_recording_is_the_documented_match() -> None:
    replay = MatchReplay.model_validate_json(COMMITTED.read_text(encoding="utf-8"))

    assert (replay.seats.white.id, replay.seats.black.id) == (
        DEFAULT_WHITE,
        DEFAULT_BLACK,
    )
    assert replay.status == "finished"
    assert replay.frames[-1].event.type == "match_won"
    assert replay.match_id == MATCH_ID
    assert DEFAULT_SEED == 2
    assert len(COMMITTED.read_bytes()) <= 64 * 1024
