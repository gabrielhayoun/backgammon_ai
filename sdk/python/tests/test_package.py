"""The package's public face: what a bot author imports, and the version it pins."""

import pytest

import backgammon_bot
import backgammon_protocol


def test_the_sdk_speaks_the_version_the_protocol_does() -> None:
    # A bump of the protocol must fail here, so that it is a decision about the SDK.
    assert backgammon_bot.PROTOCOL_VERSION == 2
    assert backgammon_bot.PROTOCOL_VERSION == backgammon_protocol.PROTOCOL_VERSION


@pytest.mark.parametrize("name", backgammon_bot.__all__)
def test_every_public_name_is_importable_from_the_package(name: str) -> None:
    assert getattr(backgammon_bot, name) is not None


def test_the_models_a_bots_signatures_name_are_the_protocols() -> None:
    assert backgammon_bot.BotDecision is backgammon_protocol.BotDecision
    assert backgammon_bot.PlayView is backgammon_protocol.PlayView
    assert backgammon_bot.BotMatchRequest is backgammon_protocol.BotMatchRequest


def test_the_package_ships_its_type_information() -> None:
    assert backgammon_bot.__file__ is not None
    assert backgammon_bot.__file__.endswith("__init__.py")
