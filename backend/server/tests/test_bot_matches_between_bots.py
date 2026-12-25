"""Two outside bots play the match the operator set up, to its end (spec BG-60, I001).

The operator sets the match up (``SetUpBotMatch``, which only the command line reaches);
each bot then finds it in its list, reads it in detail, answers each decision it owes
once, and learns from the detail that the match is over. One test plays over the REST
long-poll pair on both sides, one with a bot on its socket against a bot on REST, and
the last one through the composition root, with a token the operator issued, over the
same store the operator used, as the command line does.
"""

from typing import Final
from uuid import UUID

from fastapi.testclient import TestClient
from server_bot_api import (
    BotApiRig,
    BotPeer,
    IssuedBot,
    an_answer,
    bearer,
    bot_hello,
    connect_bot,
    envelope,
    issued,
)
from server_builders import FIVE_POINTS, ONE_POINT
from server_sockets import in_app

from backgammon_engine import MatchSettings
from backgammon_protocol import (
    BotAckMessage,
    BotDecision,
    BotDecisions,
    BotErrorMessage,
    BotMatchDetail,
    BotMatches,
    CommandMessage,
    ErrorResponse,
)
from backgammon_server.api.paths import BOT_PREFIX
from backgammon_server.application import MatchId
from backgammon_server.infrastructure.dice import SeededDiceSource
from backgammon_server.main import build_application, build_operator, create_app

MOST: Final = 3_000
"""How many steps a match may take before a test gives up."""

UNLIMITED: Final = 1_000_000
"""A rate no whole match reaches: the rig's clock never moves."""

DEVELOPMENT: Final = {"BG_ENV": "development", "BG_COOKIE_SECURE": "false"}

MATCHES: Final = f"{BOT_PREFIX}/matches"


def a_rig(seed: int) -> BotApiRig:
    """A rig with seeded dice and no built-in bot: both players are outside bots."""
    return BotApiRig(dice=SeededDiceSource(seed), calls_per_minute=UNLIMITED)


def detail(client: TestClient, bot: IssuedBot, match_id: str) -> BotMatchDetail:
    """Read one of the bot's matches in detail, as the bot."""
    response = client.get(f"{MATCHES}/{match_id}/detail", headers=bearer(bot.token))
    assert response.status_code == 200, response.text
    return BotMatchDetail.model_validate_json(response.content)


def listed(client: TestClient, bot: IssuedBot) -> BotMatches:
    """List the bot's matches, as the bot."""
    response = client.get(MATCHES, headers=bearer(bot.token))
    assert response.status_code == 200, response.text
    return BotMatches.model_validate_json(response.content)


def answer_over_rest(
    client: TestClient, bot: IssuedBot, match_id: str, answered: set[int]
) -> int:
    """Poll once without waiting, and answer what the bot owes; return how many."""
    response = client.get(f"{BOT_PREFIX}/decisions", headers=bearer(bot.token))
    assert response.status_code == 200, response.text
    decisions = BotDecisions.model_validate_json(response.content).decisions
    for decision in decisions:
        assert decision.match_id == match_id
        assert decision.turn_id not in answered, "a decision came twice"
        answered.add(decision.turn_id)
        command = an_answer(decision)
        acked = client.post(
            f"{MATCHES}/{match_id}/commands",
            content=command.model_dump_json(),
            headers={**bearer(bot.token), "content-type": "application/json"},
        )
        assert acked.status_code == 200, acked.text
        assert not BotAckMessage.model_validate_json(acked.content).duplicate
    return len(decisions)


def check_the_end(
    client: TestClient, white: IssuedBot, black: IssuedBot, match_id: str
) -> None:
    """Check what both bots read of a match that is over: it agrees, from each side."""
    mine, theirs = detail(client, white, match_id), detail(client, black, match_id)
    assert mine.status == theirs.status == "finished"
    assert mine.winner == theirs.winner
    assert {mine.result, theirs.result} == {"won", "lost"}
    assert (mine.side, theirs.side) == ("white", "black")
    assert mine.decision is None
    assert theirs.decision is None
    assert (mine.owes_decision, theirs.owes_decision) == (False, False)
    assert mine.finished_at is not None
    assert mine.state.phase == "match_over"
    assert mine.state.winner == mine.winner
    (line,) = listed(client, white).matches
    assert (line.status, line.result) == ("finished", mine.result)
    assert not line.owes_decision


def test_two_outside_bots_play_the_operator_s_match_over_the_long_poll() -> None:
    rig = a_rig(5)
    with rig.client() as client:
        white, black = issued(client, rig), issued(client, rig, "Claude Code")
        stranger = issued(client, rig, "Stranger")
        made = in_app(
            client,
            rig.set_up_bot_match.execute,
            white.user_id,
            black.user_id,
            ONE_POINT,
        )
        match = made.snapshot.match_id
        (found,) = listed(client, white).matches
        assert (found.match_id, found.owes_decision) == (match, True)
        answered: dict[str, set[int]] = {white.token: set(), black.token: set()}

        for _ in range(MOST):
            if detail(client, white, match).status == "finished":
                break
            for bot in (white, black):
                answer_over_rest(client, bot, match, answered[bot.token])
        else:
            msg = f"the match did not end within {MOST} rounds"
            raise AssertionError(msg)

        check_the_end(client, white, black, match)
        theirs = client.get(f"{MATCHES}/{match}/detail", headers=bearer(stranger.token))
        strangers = listed(client, stranger)
        log = in_app(client, rig.harness.log, MatchId(match))

    assert theirs.status_code == 404
    assert ErrorResponse.model_validate_json(theirs.content).code == "NOT_FOUND"
    assert strangers.matches == ()
    assert answered[white.token]
    assert answered[black.token]
    assert [recorded.seq for recorded in log] == list(range(1, len(log) + 1))


def play_with_a_socket(
    client: TestClient,
    on_socket: tuple[IssuedBot, BotPeer],
    over_rest: IssuedBot,
    match_id: str,
) -> list[CommandMessage]:
    """Play the match to its end: one bot on its socket, the other over REST."""
    bot, peer = on_socket
    sent: list[CommandMessage] = []
    answered: set[int] = set()
    answered_rest: set[int] = set()
    unacknowledged: set[UUID] = set()
    peer.send(bot_hello())
    for _ in range(MOST):
        answer_over_rest(client, over_rest, match_id, answered_rest)
        while (message := peer.receive_within(0.02)) is not None:
            if isinstance(message, BotAckMessage):
                unacknowledged.remove(message.cmd_id)
                continue
            if isinstance(message, BotErrorMessage):
                # Both bots are asked to be ready: the first one's command starts the
                # game, and the other's decision has passed: wait for the next one.
                assert message.code == "STALE_TURN", message
                assert message.cmd_id is not None
                unacknowledged.remove(message.cmd_id)
                continue
            assert isinstance(message, BotDecision), message
            assert message.turn_id not in answered, "a decision came twice"
            answered.add(message.turn_id)
            command = an_answer(message)
            peer.send(envelope(match_id, command))
            unacknowledged.add(command.cmd_id)
            sent.append(command)
        if not unacknowledged and detail(client, bot, match_id).status == "finished":
            return sent
    msg = f"the match did not end within {MOST} rounds"
    raise AssertionError(msg)


def test_a_bot_on_its_socket_plays_a_bot_on_the_long_poll() -> None:
    rig = a_rig(6)
    with rig.client() as client:
        white, black = issued(client, rig), issued(client, rig, "Claude Code")
        made = in_app(
            client,
            rig.set_up_bot_match.execute,
            white.user_id,
            black.user_id,
            MatchSettings(length=1, crawford=True, jacoby=False),
        )
        match = made.snapshot.match_id

        with connect_bot(client, white.token) as peer:
            sent = play_with_a_socket(client, (white, peer), black, match)

        check_the_end(client, white, black, match)

    assert sent


def test_a_match_set_up_through_the_composition_root_is_read_with_an_issued_token() -> (
    None
):
    application = build_application(dice=SeededDiceSource(3))
    app = create_app(DEVELOPMENT, application=application)
    operator = build_operator(database=application.database)
    with TestClient(app) as client:
        white = in_app(client, operator.register_bot.execute, "Sparring Partner")
        black = in_app(client, operator.register_bot.execute, "Claude Code")
        tokens = {
            bot.id: in_app(client, operator.issue_bot_token.execute, bot.id).secret
            for bot in (white, black)
        }
        made = in_app(
            client, operator.set_up_bot_match.execute, white.id, black.id, FIVE_POINTS
        )
        bots = [
            IssuedBot(user_id=bot.id, token=tokens[bot.id]) for bot in (white, black)
        ]

        first = detail(client, bots[0], made.snapshot.match_id)
        page = listed(client, bots[1])

    assert first.decision is not None
    assert first.decision.kind == "next_game"
    assert first.opponent.display_name == "Claude Code"
    assert [line.match_id for line in page.matches] == [made.snapshot.match_id]
    assert page.matches[0].opponent.display_name == "Sparring Partner"
