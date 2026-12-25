"""The example bot and its command line (BG-51, U007)."""

# ruff: noqa: S311 - seeded game play, not secrets
import random

import pytest
from random_bot import DEFAULT_URL, RandomBot, main
from sdk_builders import decision
from sdk_rest import TOKEN

pytestmark = pytest.mark.anyio


async def test_the_example_bot_plays_one_of_the_legal_plays() -> None:
    owed = decision("play")
    bot = RandomBot(random.Random(1))

    chosen = {(await bot.choose_play(owed)).id for _ in range(60)}

    assert chosen == {play.id for play in owed.plays or ()}


async def test_a_seeded_example_bot_plays_the_same_game_again() -> None:
    owed = decision("play")

    first = [(await RandomBot(random.Random(7)).choose_play(owed)).id for _ in range(5)]
    again = [(await RandomBot(random.Random(7)).choose_play(owed)).id for _ in range(5)]

    assert first == again


async def test_the_example_bot_keeps_the_defaults_of_the_cube() -> None:
    bot = RandomBot()

    assert await bot.offer_double(decision("turn")) is False
    assert await bot.respond_to_double(decision("double")) == "take"
    assert await bot.respond_to_resignation(decision("resignation")) is True


def test_the_command_line_needs_a_token(capsys: pytest.CaptureFixture[str]) -> None:
    status = main([], {})

    assert status == 2
    assert "BG_BOT_TOKEN" in capsys.readouterr().err


def test_the_command_line_reports_what_the_sdk_refuses_without_the_token(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status = main(
        ["--length", "1"], {"BG_BOT_TOKEN": TOKEN, "BG_SERVER_URL": "ftp://x"}
    )

    captured = capsys.readouterr()
    assert status == 1
    assert "http" in captured.err
    assert TOKEN not in captured.err + captured.out


def test_the_command_line_refuses_an_unknown_transport() -> None:
    with pytest.raises(SystemExit) as raised:
        main(["--transport", "carrier-pigeon"], {"BG_BOT_TOKEN": TOKEN})

    assert raised.value.code == 2


def test_the_command_line_explains_itself(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as raised:
        main(["--help"], {})

    assert raised.value.code == 0
    assert "random legal play" in capsys.readouterr().out


def test_the_server_is_local_by_default() -> None:
    assert DEFAULT_URL == "http://localhost:8000"
