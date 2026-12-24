"""Complete matches over the socket, against the Random bot (spec BG-24, I013).

A person plays a 3-point match through the match channel as a browser would: it says
``hello``, applies every event in order, and answers each decision once, while it is
current; it doubles at its first chance. The bot is an in-process agent with a seeded
random policy, and the dice are seeded, so every example replays exactly; BG-24's
composition-root test plays the real bot in the real process pool.
"""

import functools
import random

import pytest
from server_builders import ALICE, RANDOM, THREE_POINTS
from server_sessions import InstantAgent
from server_sockets import (
    ClientView,
    SocketRig,
    connect,
    hello,
    in_app,
    play_to_the_end,
    sign_in,
)

from backgammon_ai.policies import RandomPolicy
from backgammon_protocol import AckMessage, OfferDoubleMessage, match_view
from backgammon_server.infrastructure.dice import SeededDiceSource


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_person_plays_a_whole_match_against_the_random_bot_over_the_socket(
    seed: int,
) -> None:
    bot = InstantAgent(RandomPolicy(random.Random(seed)))  # noqa: S311 - seeded game play
    rig = SocketRig(dice=SeededDiceSource(seed), agents={RANDOM.id: bot})
    with rig.client() as client:
        sign_in(client, rig, ALICE)
        match = in_app(
            client, functools.partial(rig.harness.against_bot, settings=THREE_POINTS)
        )
        view = ClientView()

        with connect(client, match) as alice:
            alice.send(hello())
            sent = play_to_the_end(alice, view, double_once=True)
        state, version = in_app(client, rig.harness.current, match)
        log = in_app(client, rig.harness.log, match)

    assert view.over
    assert (view.seq, view.state) == (version, match_view(state))
    assert view.presence is not None
    assert (view.presence.white, view.presence.black) == ("online", "online")
    for command in sent:
        assert view.answers[command.cmd_id] == [
            AckMessage(type="ack", cmd_id=command.cmd_id, duplicate=False)
        ]
    recorded = {event.cmd_id for event in log}
    assert {str(command.cmd_id) for command in sent} <= recorded
    assert any(isinstance(command, OfferDoubleMessage) for command in sent)
    assert bot.requests
