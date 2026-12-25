"""A small world for the Player's tests: a fake platform, a fake clock and a Player.

The tests import this module as ``mcp_world``. :func:`world` makes the three, with one
match in progress, in the state the test gives.
"""

from dataclasses import dataclass
from uuid import UUID

from mcp_builders import detail
from mcp_fakes import FakeClock, FakeGateway

from backgammon_bot.ids import uuid7
from backgammon_mcp.player import Player
from backgammon_protocol import BotMatchDetail


@dataclass
class World:
    """A fake platform, its clock and a Player over them."""

    gateway: FakeGateway
    clock: FakeClock
    player: Player
    ids: list[UUID]
    """The command ids the Player made, in order."""


def world(match: BotMatchDetail | None = None) -> World:
    """Make a world with one match; by default the bot owes a turn in it.

    :param match: The match as the platform reads it to start with.
    """
    clock = FakeClock()
    gateway = FakeGateway(clock)
    gateway.put(match or detail("turn"))
    ids: list[UUID] = []

    def new_id() -> UUID:
        ids.append(uuid7())
        return ids[-1]

    player = Player(gateway, sleep=clock.sleep, now=clock.now, new_command_id=new_id)
    return World(gateway, clock, player, ids)
