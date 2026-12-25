"""The ``Bot`` protocol: one method to write, four with defaults (BG-51, Q003)."""

# ruff: noqa: ARG002 - bots implement the protocol, whether or not they use the decision
from typing import Literal

import pytest
from sdk_builders import decision

from backgammon_bot import Bot, BotDecision, PlayView

pytestmark = pytest.mark.anyio


class FirstPlay(Bot):
    """The plainest bot: it plays the first legal play and keeps every default."""

    async def choose_play(self, decision: BotDecision) -> PlayView:
        assert decision.plays
        return decision.plays[0]


class Structural:
    """A bot that does not subclass ``Bot``: it must say everything itself."""

    async def choose_play(self, decision: BotDecision) -> PlayView:
        assert decision.plays
        return decision.plays[-1]

    async def offer_double(self, decision: BotDecision) -> bool:
        return True

    async def respond_to_double(self, decision: BotDecision) -> Literal["take", "drop"]:
        return "drop"

    async def respond_to_resignation(self, decision: BotDecision) -> bool:
        return False

    async def next_game(self, decision: BotDecision) -> None:
        return None


class Doubler(FirstPlay):
    """A bot that overrides one default."""

    async def offer_double(self, decision: BotDecision) -> bool:
        return True


async def test_the_default_bot_never_doubles() -> None:
    assert await FirstPlay().offer_double(decision("turn")) is False


async def test_the_default_bot_takes_a_double() -> None:
    assert await FirstPlay().respond_to_double(decision("double")) == "take"


async def test_the_default_bot_accepts_a_resignation() -> None:
    assert await FirstPlay().respond_to_resignation(decision("resignation")) is True


async def test_the_default_bot_has_nothing_to_do_between_games() -> None:
    await FirstPlay().next_game(decision("next_game"))


async def test_the_play_is_the_bots_own() -> None:
    play = await FirstPlay().choose_play(decision("play"))

    assert play.id == 0


async def test_a_default_can_be_overridden() -> None:
    assert await Doubler().offer_double(decision("turn")) is True


def test_a_bot_that_forgets_to_choose_plays_cannot_be_made() -> None:
    class Forgetful(Bot):
        """Subclasses ``Bot`` and writes nothing."""

    with pytest.raises(TypeError, match="choose_play"):
        Forgetful()  # type: ignore[abstract]


def test_a_class_with_all_five_methods_is_a_bot_without_subclassing() -> None:
    bot: Bot = Structural()  # type-checked: the protocol is structural

    assert bot is not None
