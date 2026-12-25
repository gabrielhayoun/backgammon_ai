"""A bot's list of matches and one match in detail, through ``TestClient`` (spec BG-60,
I001).

Each test opens one client in a ``with`` block over a ``BotApiRig``: the operator's use
cases register bots, issue their tokens and set matches up in the app's event loop, and
the test calls the API as a bot would, with its Bearer token. Every body is read with
the protocol.
"""

from collections.abc import Iterator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from server_bot_api import (
    TO_THREE,
    BotApiRig,
    IssuedBot,
    bearer,
    issued,
)
from server_builders import ALICE, FIVE_POINTS, RANDOM, principal
from server_fakes import ScriptedDice
from server_sessions import GatedAgent, eventually
from server_sockets import in_app

from backgammon_protocol import (
    BotDecision,
    BotDecisions,
    BotMatchDetail,
    BotMatches,
    ErrorResponse,
    MatchSnapshot,
)
from backgammon_server.api.paths import BOT_PREFIX
from backgammon_server.api.sessions import SESSION_COOKIE_NAME
from backgammon_server.application import MatchId
from backgammon_server.application.start_match import AgainstBot, NewMatch

MATCHES = f"{BOT_PREFIX}/matches"


def refusal(response: Response, status: int, code: str) -> ErrorResponse:
    """Check a refusal's status and code, and return its body."""
    assert response.status_code == status, response.text
    body = ErrorResponse.model_validate_json(response.content)
    assert body.code == code
    return body


def listed(client: TestClient, bot: IssuedBot, **params: object) -> BotMatches:
    """List the bot's matches, as the bot."""
    response = client.get(MATCHES, params=params, headers=bearer(bot.token))  # type: ignore[arg-type]
    assert response.status_code == 200, response.text
    return BotMatches.model_validate_json(response.content)


def detail(client: TestClient, bot: IssuedBot, match_id: str) -> BotMatchDetail:
    """Read one of the bot's matches in detail, as the bot."""
    response = client.get(f"{MATCHES}/{match_id}/detail", headers=bearer(bot.token))
    assert response.status_code == 200, response.text
    return BotMatchDetail.model_validate_json(response.content)


def start(client: TestClient, bot: IssuedBot) -> MatchSnapshot:
    """Start a 3-point match against the Random bot, as the bot."""
    response = client.post(
        MATCHES,
        json={"opponent": RANDOM.id, "format": TO_THREE},
        headers=bearer(bot.token),
    )
    assert response.status_code == 201, response.text
    return MatchSnapshot.model_validate_json(response.content)


def polled(client: TestClient, bot: IssuedBot) -> BotDecision:
    """Poll until the bot owes a decision, and return the first."""
    response = client.get(
        f"{BOT_PREFIX}/decisions", params={"wait": 10}, headers=bearer(bot.token)
    )
    assert response.status_code == 200, response.text
    return BotDecisions.model_validate_json(response.content).decisions[0]


def set_up(
    client: TestClient, rig: BotApiRig, white: IssuedBot, black: IssuedBot
) -> MatchId:
    """Have the operator set up a 5-point match between two outside bots."""
    made = in_app(
        client, rig.set_up_bot_match.execute, white.user_id, black.user_id, FIVE_POINTS
    )
    return made.snapshot.match_id


@pytest.fixture
def rig() -> BotApiRig:
    return BotApiRig(dice=ScriptedDice((3, 1), (3, 1), (3, 1)))


@pytest.fixture
def client(rig: BotApiRig) -> Iterator[TestClient]:
    with rig.client() as opened:
        yield opened


# --------------------------------------------------------------------- the list


def test_a_bot_without_a_match_lists_an_empty_page(
    rig: BotApiRig, client: TestClient
) -> None:
    bot = issued(client, rig)

    page = listed(client, bot)

    assert page == BotMatches(matches=(), next_cursor=None)


def test_a_bot_lists_the_match_it_started_with_what_it_owes(
    rig: BotApiRig, client: TestClient
) -> None:
    bot = issued(client, rig)
    match = start(client, bot)
    polled(client, bot)

    (line,) = listed(client, bot).matches

    assert line.match_id == match.match_id
    assert (line.side, line.opponent.id, line.opponent.kind) == (
        "white",
        RANDOM.id,
        "bot",
    )
    assert line.format.type == "match"
    assert (line.status, line.owes_decision, line.result) == ("in_progress", True, None)


def test_the_list_pages_newest_first_and_refuses_what_it_did_not_give(
    rig: BotApiRig, client: TestClient
) -> None:
    bot = issued(client, rig)
    oldest, middle, newest = (start(client, bot).match_id for _ in range(3))

    first = listed(client, bot, limit=2)
    second = listed(client, bot, limit=2, cursor=first.next_cursor)

    assert [line.match_id for line in first.matches] == [newest, middle]
    assert first.next_cursor is not None
    assert [line.match_id for line in second.matches] == [oldest]
    assert second.next_cursor is None


@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 101}, {"limit": "many"}, {"cursor": "not-a-cursor"}],
    ids=["zero", "too-many", "not-a-number", "a-foreign-cursor"],
)
def test_a_bad_limit_or_cursor_is_refused(
    rig: BotApiRig, client: TestClient, params: dict[str, object]
) -> None:
    bot = issued(client, rig)

    response = client.get(MATCHES, params=params, headers=bearer(bot.token))  # type: ignore[arg-type]

    refusal(response, 422, "INVALID_MESSAGE")


def test_a_bot_lists_the_matches_the_operator_set_up_for_it(
    rig: BotApiRig, client: TestClient
) -> None:
    white, black = issued(client, rig), issued(client, rig, "Other")
    match = set_up(client, rig, white, black)

    (theirs,) = listed(client, black).matches
    (mine,) = listed(client, white).matches

    assert mine.match_id == theirs.match_id == match
    assert (mine.side, theirs.side) == ("white", "black")
    assert (mine.opponent.id, theirs.opponent.id) == (black.user_id, white.user_id)
    assert (mine.owes_decision, theirs.owes_decision) == (True, True)
    assert mine.format.type == "match"


def test_a_bot_lists_only_its_own_matches(rig: BotApiRig, client: TestClient) -> None:
    bot, other = issued(client, rig), issued(client, rig, "Other")
    start(client, other)
    mine = start(client, bot)
    in_app(
        client,
        rig.start_match.execute,
        principal(ALICE),
        NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=RANDOM.id)),
    )

    page = listed(client, bot)

    assert [line.match_id for line in page.matches] == [mine.match_id]


# --------------------------------------------------------------------- the detail


def test_the_detail_carries_the_decision_a_poll_lists(
    rig: BotApiRig, client: TestClient
) -> None:
    bot = issued(client, rig)
    match = start(client, bot)
    decision = polled(client, bot)

    report = detail(client, bot, match.match_id)

    assert report.decision == decision
    assert report.seq == decision.turn_id
    assert report.state == decision.state
    assert (report.match_id, report.side, report.owes_decision) == (
        match.match_id,
        "white",
        True,
    )
    assert report.decision.plays is not None


def test_the_detail_of_an_operator_s_match_asks_the_bot_to_be_ready(
    rig: BotApiRig, client: TestClient
) -> None:
    white, black = issued(client, rig), issued(client, rig, "Other")
    match = set_up(client, rig, white, black)

    report = detail(client, black, match)

    assert report.decision is not None
    assert (report.decision.kind, report.decision.side) == ("next_game", "black")
    assert report.decision.actions == ("ready",)
    assert (report.seq, report.state.phase) == (1, "game_over")


def test_a_match_that_waits_on_the_opponent_owes_the_bot_nothing() -> None:
    gated = GatedAgent()
    rig = BotApiRig(dice=ScriptedDice((1, 3)), agents={RANDOM.id: gated})
    with rig.client() as client:
        bot = issued(client, rig)
        match = start(client, bot)
        portal = client.portal
        assert portal is not None
        portal.call(eventually, lambda: gated.waiting is not None)

        report = detail(client, bot, match.match_id)
        (line,) = listed(client, bot).matches

    assert report.decision is None
    assert report.owes_decision is False
    assert line.owes_decision is False


def test_a_bot_reads_only_its_own_matches_and_is_never_told_whether_others_exist(
    rig: BotApiRig, client: TestClient
) -> None:
    bot, other = issued(client, rig), issued(client, rig, "Other")
    theirs = start(client, other)
    guests = in_app(
        client,
        rig.start_match.execute,
        principal(ALICE),
        NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=RANDOM.id)),
    )
    attempts = [
        client.get(f"{MATCHES}/{match_id}/detail", headers=bearer(bot.token))
        for match_id in (theirs.match_id, guests.match_id, "m-404")
    ]

    bodies = [refusal(response, 404, "NOT_FOUND") for response in attempts]

    stripped = {
        body.message.replace(match_id, "<id>")
        for body, match_id in zip(
            bodies, (theirs.match_id, guests.match_id, "m-404"), strict=True
        )
    }
    assert len(stripped) == 1
    assert ALICE.id not in attempts[1].text


def test_a_match_id_that_is_no_identifier_is_refused(
    rig: BotApiRig, client: TestClient
) -> None:
    bot = issued(client, rig)

    response = client.get(f"{MATCHES}/m%201/detail", headers=bearer(bot.token))

    refusal(response, 422, "INVALID_MESSAGE")


# --------------------------------------------------------------------- tokens


@pytest.mark.parametrize("path", [MATCHES, f"{MATCHES}/m-1/detail"])
def test_both_reads_ignore_a_valid_session_cookie(
    rig: BotApiRig, client: TestClient, path: str
) -> None:
    session = in_app(client, rig.sign_in, ALICE)

    response = client.get(path, headers={"cookie": f"{SESSION_COOKIE_NAME}={session}"})

    refusal(response, 401, "NOT_AUTHENTICATED")


def test_both_reads_count_against_the_token_s_rate() -> None:
    rig = BotApiRig(calls_per_minute=2)
    with rig.client() as client:
        bot = issued(client, rig)
        first = client.get(MATCHES, headers=bearer(bot.token))
        second = client.get(f"{MATCHES}/m-1/detail", headers=bearer(bot.token))

        third = client.get(MATCHES, headers=bearer(bot.token))
        fourth = client.get(f"{MATCHES}/m-1/detail", headers=bearer(bot.token))
        rig.harness.clock.advance(timedelta(seconds=61))
        later = client.get(MATCHES, headers=bearer(bot.token))

    assert (first.status_code, second.status_code) == (200, 404)
    refusal(third, 429, "LIMIT_REACHED")
    refusal(fourth, 429, "LIMIT_REACHED")
    assert third.headers["retry-after"] == "60"
    assert later.status_code == 200
