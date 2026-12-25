"""The tools that act: each sends one command, as the model was shown the decision."""

from collections.abc import Awaitable, Callable

import pytest
from mcp_builders import MATCH, detail, state
from mcp_world import World, world

from backgammon_mcp.errors import ToolRefusal
from backgammon_mcp.views import ActionResult
from backgammon_protocol import CommandMessage

pytestmark = pytest.mark.anyio

type Act = Callable[[World], Awaitable[ActionResult]]


async def look(w: World) -> None:
    """Show the model the match, as a model does before it acts."""
    await w.player.get_match_state(MATCH)


def shape(command: CommandMessage) -> dict[str, object]:
    """Return a command as the wire writes it, without its id."""
    wire = command.model_dump(mode="json")
    del wire["cmd_id"]
    return wire


@pytest.mark.parametrize(
    ("kind", "act", "sent"),
    [
        (
            "turn",
            lambda w: w.player.roll_dice(MATCH),
            {"type": "roll", "turn_id": 3},
        ),
        (
            "play",
            lambda w: w.player.make_play(MATCH, 1),
            {"type": "submit_play", "turn_id": 3, "play_id": 1},
        ),
        (
            "turn",
            lambda w: w.player.offer_double(MATCH),
            {"type": "offer_double", "turn_id": 3},
        ),
        (
            "double",
            lambda w: w.player.respond_to_double(MATCH, "take"),
            {"type": "respond_double", "turn_id": 3, "response": "take"},
        ),
        (
            "double",
            lambda w: w.player.respond_to_double(MATCH, "drop"),
            {"type": "respond_double", "turn_id": 3, "response": "drop"},
        ),
        (
            "turn",
            lambda w: w.player.offer_resignation(MATCH, "gammon"),
            {"type": "offer_resign", "turn_id": 3, "level": "gammon"},
        ),
        (
            "resignation",
            lambda w: w.player.respond_to_resignation(MATCH, True),
            {"type": "respond_resign", "turn_id": 3, "accept": True},
        ),
        (
            "resignation",
            lambda w: w.player.respond_to_resignation(MATCH, False),
            {"type": "respond_resign", "turn_id": 3, "accept": False},
        ),
        (
            "next_game",
            lambda w: w.player.ready_for_next_game(MATCH),
            {"type": "ready", "turn_id": 3},
        ),
    ],
)
async def test_each_action_sends_its_command_with_the_turn_it_was_shown(
    kind: str, act: Act, sent: dict[str, object]
) -> None:
    w = world(detail(kind, turn_id=3))
    await look(w)

    await act(w)

    ((match_id, command),) = w.gateway.sent
    assert match_id == MATCH
    assert shape(command) == sent
    assert command.cmd_id == w.ids[0]
    assert command.cmd_id.version == 7


@pytest.mark.parametrize(
    ("act", "action", "next_step"),
    [
        (lambda w: w.player.roll_dice(MATCH), "roll_dice", "list_legal_plays"),
        (lambda w: w.player.offer_double(MATCH), "offer_double", "wait_for_turn"),
        (
            lambda w: w.player.offer_resignation(MATCH, "single"),
            "offer_resignation",
            "wait_for_turn",
        ),
    ],
)
async def test_an_action_says_what_it_did_and_what_to_call_next(
    act: Act, action: str, next_step: str
) -> None:
    w = world(detail("turn"))
    await look(w)

    result = await act(w)

    assert (result.match_id, result.action) == (MATCH, action)
    assert result.duplicate is False
    assert next_step in result.next_step


@pytest.mark.parametrize("play", [1, "1", " 1 ", "13/7 8/7", "8/7 13/7", "13/7*, 8/7"])
async def test_a_play_is_named_by_its_id_or_its_notation(play: int | str) -> None:
    w = world(detail("play"))
    await look(w)

    result = await w.player.make_play(MATCH, play)

    ((_, command),) = w.gateway.sent
    assert shape(command)["play_id"] == 1
    assert result.summary == "You played 1: 13/7 8/7."


@pytest.mark.parametrize(
    ("play", "named"),
    [(9, "no legal play with the id 9"), ("24/10", "No legal play is written '24/10'")],
)
async def test_a_play_that_is_not_legal_is_refused_with_the_legal_plays(
    play: int | str, named: str
) -> None:
    w = world(detail("play"))
    await look(w)

    with pytest.raises(ToolRefusal) as refusal:
        await w.player.make_play(MATCH, play)

    message = str(refusal.value)
    assert named in message
    assert "  0: 24/18 18/17" in message
    assert "no other play is accepted" in message
    assert w.gateway.sent == []


async def test_a_model_that_has_not_looked_is_shown_the_match_first() -> None:
    w = world(detail("turn"))

    with pytest.raises(ToolRefusal) as refusal:
        await w.player.roll_dice(MATCH)

    message = str(refusal.value)
    assert "you had not looked at this match yet" in message
    assert "call it again" in message
    assert "Position, on your numbering" in message
    assert w.gateway.sent == []

    await w.player.roll_dice(MATCH)  # it has seen the decision now

    assert len(w.gateway.sent) == 1


async def test_nothing_is_sent_when_nothing_is_owed() -> None:
    w = world(detail(None))

    with pytest.raises(ToolRefusal, match=r"You owe nothing now.*wait_for_turn"):
        await w.player.roll_dice(MATCH)

    assert w.gateway.sent == []


async def test_nothing_is_sent_when_the_match_is_over() -> None:
    w = world(detail("over"))

    with pytest.raises(ToolRefusal, match="The match is over"):
        await w.player.make_play(MATCH, 0)

    assert w.gateway.sent == []


async def test_an_action_not_listed_is_refused_with_what_is_allowed() -> None:
    w = world(detail("turn"))
    await look(w)

    with pytest.raises(ToolRefusal) as refusal:
        await w.player.make_play(MATCH, 0)

    message = str(refusal.value)
    assert "make_play is not an action you may take now" in message
    assert "roll_dice, offer_double, offer_resignation" in message
    assert w.gateway.sent == []


async def test_a_double_the_server_does_not_list_is_refused_with_the_reason() -> None:
    w = world(
        detail(
            "turn",
            actions=["roll", "offer_resign"],
            view=state("turn_start", crawford="crawford"),
        )
    )
    await look(w)

    with pytest.raises(ToolRefusal, match="offer_double is not an action") as refusal:
        await w.player.offer_double(MATCH)

    assert "Crawford game" in str(refusal.value)
    assert w.gateway.sent == []


async def test_an_answered_decision_is_forgotten_so_it_is_never_answered_twice() -> (
    None
):
    w = world(detail("turn"))
    w.gateway.then(MATCH, detail("play", turn_id=2))
    await look(w)
    await w.player.roll_dice(MATCH)

    with pytest.raises(ToolRefusal, match="you had not looked"):
        await w.player.roll_dice(MATCH)

    assert len(w.gateway.sent) == 1


async def test_a_new_command_id_is_made_for_each_command() -> None:
    w = world(detail("turn"))
    w.gateway.then(MATCH, detail("turn", turn_id=2))
    await look(w)
    await w.player.roll_dice(MATCH)
    await look(w)

    await w.player.roll_dice(MATCH)

    first, second = (command.cmd_id for _, command in w.gateway.sent)
    assert first != second
    assert [first, second] == w.ids


async def test_a_decision_that_passed_is_refused_as_stale_and_not_applied() -> None:
    w = world(detail("turn", turn_id=1))
    await look(w)
    w.gateway.put(detail("turn", turn_id=2))  # the match moved on without this model

    with pytest.raises(ToolRefusal, match=r"moved on.*get_match_state"):
        await w.player.roll_dice(MATCH)

    assert w.gateway.applied == []
    with pytest.raises(ToolRefusal, match="you had not looked"):
        await w.player.roll_dice(MATCH)  # the passed decision was forgotten


async def test_a_ready_that_arrives_after_the_other_bots_is_a_stale_turn() -> None:
    w = world(detail("next_game", turn_id=5))
    await look(w)
    w.gateway.put(detail(None))  # the other bot was ready first: the game has begun

    with pytest.raises(ToolRefusal, match="moved on"):
        await w.player.ready_for_next_game(MATCH)

    assert w.gateway.applied == []
