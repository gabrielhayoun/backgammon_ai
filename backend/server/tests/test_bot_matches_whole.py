"""An outside bot finishes whole matches against the Random bot (spec BG-50, I006).

The bot plays as an SDK will: it starts a match, learns each decision it owes from the
long-poll or from its socket, answers each one once with a new command id, and stops
once the match is over, which it reads from the match itself (no decision comes for a
match that has ended). In the rig the Random bot is an in-process agent with a seeded
policy and the dice are seeded, so every match replays exactly; the last test plays
through the composition root, with the real Random bot in the real process pool and a
token the operator issued.
"""

from typing import Final
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from server_bot_api import (
    BotApiRig,
    BotPeer,
    IssuedBot,
    a_random_bot,
    an_answer,
    bearer,
    bot_hello,
    connect_bot,
    envelope,
    issued,
)
from server_builders import RANDOM
from server_sockets import in_app

from backgammon_protocol import (
    BotAckMessage,
    BotDecision,
    BotDecisions,
    CommandMessage,
    MatchSnapshot,
)
from backgammon_server.api.paths import BOT_PREFIX
from backgammon_server.application import MatchId
from backgammon_server.infrastructure.dice import SeededDiceSource
from backgammon_server.main import (
    RANDOM_BOT_ID,
    build_application,
    build_operator,
    create_app,
)

MOST: Final = 2_000
"""How many steps a match may take before a test gives up."""

DEVELOPMENT: Final = {"BG_ENV": "development", "BG_COOKIE_SECURE": "false"}

UNLIMITED: Final = 1_000_000
"""A rate no whole match reaches: the rig's clock never moves, so no call leaves the
window."""


def start(client: TestClient, bot: IssuedBot, length: int) -> MatchSnapshot:
    """Start a match to ``length`` points against the Random bot, as the bot."""
    response = client.post(
        f"{BOT_PREFIX}/matches",
        json={"opponent": RANDOM.id, "format": {"type": "match", "length": length}},
        headers=bearer(bot.token),
    )
    assert response.status_code == 201, response.text
    return MatchSnapshot.model_validate_json(response.content)


def load(client: TestClient, bot: IssuedBot, match_id: str) -> MatchSnapshot:
    """Read the match as it stands, as the bot."""
    response = client.get(f"{BOT_PREFIX}/matches/{match_id}", headers=bearer(bot.token))
    assert response.status_code == 200, response.text
    return MatchSnapshot.model_validate_json(response.content)


def over(snapshot: MatchSnapshot) -> bool:
    """Whether the match has ended."""
    return snapshot.state.phase == "match_over"


def play_over_rest(
    client: TestClient, bot: IssuedBot, match_id: str
) -> list[CommandMessage]:
    """Poll and answer every decision until the match is over; return the commands."""
    sent: list[CommandMessage] = []
    answered: set[int] = set()
    for _ in range(MOST):
        if over(load(client, bot, match_id)):
            return sent
        response = client.get(
            f"{BOT_PREFIX}/decisions", params={"wait": 1}, headers=bearer(bot.token)
        )
        assert response.status_code == 200, response.text
        for decision in BotDecisions.model_validate_json(response.content).decisions:
            assert decision.match_id == match_id
            assert decision.turn_id not in answered, "a decision came twice"
            answered.add(decision.turn_id)
            command = an_answer(decision)
            acked = client.post(
                f"{BOT_PREFIX}/matches/{match_id}/commands",
                content=command.model_dump_json(),
                headers={**bearer(bot.token), "content-type": "application/json"},
            )
            assert acked.status_code == 200, acked.text
            assert not BotAckMessage.model_validate_json(acked.content).duplicate
            sent.append(command)
    msg = f"the match did not end within {MOST} polls"
    raise AssertionError(msg)


def play_over_the_socket(
    client: TestClient, bot: IssuedBot, peer: BotPeer, match_id: str
) -> list[CommandMessage]:
    """Answer every decision the socket brings until the match is over.

    A command's ``ack`` and the decision it leads to come in either order (BG-24,
    Q016), so the bot handles each message as it comes, and never waits for an ack.
    """
    sent: list[CommandMessage] = []
    answered: set[int] = set()
    unacknowledged: set[UUID] = set()
    peer.send(bot_hello())
    for _ in range(MOST):
        message = peer.receive_within(0.2)
        if message is None:
            if not unacknowledged and over(load(client, bot, match_id)):
                return sent
            continue
        if isinstance(message, BotAckMessage):
            assert not message.duplicate
            unacknowledged.remove(message.cmd_id)
            continue
        assert isinstance(message, BotDecision), message
        assert message.turn_id not in answered, "a decision came twice"
        answered.add(message.turn_id)
        command = an_answer(message)
        peer.send(envelope(match_id, command))
        unacknowledged.add(command.cmd_id)
        sent.append(command)
    msg = f"the match did not end within {MOST} frames"
    raise AssertionError(msg)


@pytest.mark.parametrize("seed", [1, 2])
def test_a_bot_plays_a_whole_match_over_the_long_poll(seed: int) -> None:
    rig = BotApiRig(
        dice=SeededDiceSource(seed),
        agents={RANDOM.id: a_random_bot(seed)},
        calls_per_minute=UNLIMITED,
    )
    with rig.client() as client:
        bot = issued(client, rig)
        match = start(client, bot, length=3)

        sent = play_over_rest(client, bot, match.match_id)
        final = load(client, bot, match.match_id)
        log = in_app(client, rig.harness.log, MatchId(match.match_id))

    assert over(final)
    assert final.state.winner in {"white", "black"}
    recorded = {event.cmd_id for event in log}
    assert {str(command.cmd_id) for command in sent} <= recorded
    assert sent


@pytest.mark.parametrize("seed", [3, 4])
def test_a_bot_plays_a_whole_match_over_its_socket(seed: int) -> None:
    rig = BotApiRig(
        dice=SeededDiceSource(seed),
        agents={RANDOM.id: a_random_bot(seed)},
        calls_per_minute=UNLIMITED,
    )
    with rig.client() as client:
        bot = issued(client, rig)
        match = start(client, bot, length=3)

        with connect_bot(client, bot.token) as peer:
            sent = play_over_the_socket(client, bot, peer, match.match_id)
        final = load(client, bot, match.match_id)
        log = in_app(client, rig.harness.log, MatchId(match.match_id))

    assert over(final)
    recorded = {event.cmd_id for event in log}
    assert {str(command.cmd_id) for command in sent} <= recorded
    assert sent


def test_a_bot_with_an_operator_s_token_beats_or_loses_to_the_real_random_bot() -> None:
    application = build_application(dice=SeededDiceSource(7))
    app = create_app(DEVELOPMENT, application=application)
    operator = build_operator(database=application.database)
    with TestClient(app) as client:
        bot = in_app(client, operator.register_bot.execute, "Sparring Partner")
        token = in_app(client, operator.issue_bot_token.execute, bot.id).secret
        caller = IssuedBot(user_id=bot.id, token=token)
        me = client.get(f"{BOT_PREFIX}/me", headers=bearer(token))
        match = start(client, caller, length=1)

        sent = play_over_rest(client, caller, match.match_id)
        final = load(client, caller, match.match_id)

    assert me.json() == {
        "id": bot.id,
        "display_name": "Sparring Partner",
        "kind": "bot",
    }
    assert final.seats.black.id == RANDOM_BOT_ID
    assert over(final)
    assert sent
