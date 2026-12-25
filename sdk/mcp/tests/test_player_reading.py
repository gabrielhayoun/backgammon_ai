"""The tools that read: a match's state, its legal plays, the wait and the list."""

import asyncio

import pytest
from mcp_builders import MATCH, detail, page, state, summary
from mcp_world import world

from backgammon_bot import ConnectionLostError, TooManyCallsError
from backgammon_mcp.errors import ToolRefusal
from backgammon_mcp.player import MAX_WAIT, OTHER_MATCH_PAUSE, POLL_SLICE

pytestmark = pytest.mark.anyio


async def test_the_state_of_a_match_is_read_from_its_detail() -> None:
    w = world(detail("play", turn_id=4))

    seen = await w.player.get_match_state(MATCH)

    assert seen.match_id == MATCH
    assert seen.owed is not None
    assert seen.owed.turn_id == 4
    assert w.gateway.reads == [MATCH]


async def test_a_match_that_is_not_the_bots_is_not_found() -> None:
    w = world()

    with pytest.raises(ToolRefusal, match=r"no match with that id.*list_matches"):
        await w.player.get_match_state("m-stranger")


async def test_the_legal_plays_of_a_roll_are_listed_by_id() -> None:
    w = world(detail("play", turn_id=4))

    listed = await w.player.list_legal_plays(MATCH)

    assert (listed.turn_id, listed.dice) == (4, (6, 1))
    assert [choice.id for choice in listed.plays] == [0, 1, 2]


@pytest.mark.parametrize(
    ("owed", "words"),
    [
        (detail("turn"), "roll_dice"),
        (detail("double"), "respond_to_double"),
        (detail(None), "wait_for_turn"),
        (detail("over"), "The match is over"),
    ],
)
async def test_there_are_no_plays_to_list_unless_a_play_is_owed(
    owed: object, words: str
) -> None:
    w = world(owed)  # type: ignore[arg-type]

    with pytest.raises(ToolRefusal, match="no plays to choose from") as refusal:
        await w.player.list_legal_plays(MATCH)

    assert words in str(refusal.value)


async def test_a_page_of_matches_is_listed_with_its_size_and_cursor() -> None:
    w = world()
    w.gateway.pages = [page(summary("m-2", owes=True), next_cursor="more")]

    listing = await w.player.list_matches(5, "cursor-0")

    assert w.gateway.listed == [(5, "cursor-0")]
    assert [line.match_id for line in listing.matches] == ["m-2"]
    assert listing.next_cursor == "more"


# ------------------------------------------------------------------ wait_for_turn


async def test_a_wait_returns_at_once_when_a_decision_is_owed() -> None:
    w = world(detail("turn"))

    waited = await w.player.wait_for_turn(MATCH, 20)

    assert waited.outcome == "your_turn"
    assert waited.legal_plays is None
    assert w.gateway.polls == []
    assert w.clock.sleeps == []


async def test_a_wait_that_finds_a_play_carries_its_legal_plays() -> None:
    w = world(detail("play"))

    waited = await w.player.wait_for_turn(MATCH, 20)

    assert waited.outcome == "your_turn"
    assert waited.legal_plays is not None
    assert [choice.id for choice in waited.legal_plays.plays] == [0, 1, 2]


async def test_a_wait_returns_at_once_when_the_match_is_over() -> None:
    w = world(detail("over"))

    waited = await w.player.wait_for_turn(MATCH, 20)

    assert waited.outcome == "match_over"
    assert waited.state.result == "won"
    assert w.gateway.polls == []


async def test_a_wait_of_no_time_reads_the_match_and_never_polls() -> None:
    w = world(detail(None))

    waited = await w.player.wait_for_turn(MATCH, 0)

    assert waited.outcome == "keep_waiting"
    assert w.gateway.polls == []


async def test_a_wait_ends_when_the_opponent_has_played() -> None:
    w = world(detail(None))
    w.gateway.on_poll.append(lambda: w.gateway.put(detail("turn", turn_id=9)))

    waited = await w.player.wait_for_turn(MATCH, 20)

    assert waited.outcome == "your_turn"
    assert waited.state.owed is not None
    assert waited.state.owed.turn_id == 9
    assert w.gateway.polls == [POLL_SLICE]


async def test_a_wait_that_runs_out_says_to_wait_again() -> None:
    w = world(detail(None))
    started = w.clock.now()

    waited = await w.player.wait_for_turn(MATCH, 5)

    assert waited.outcome == "keep_waiting"
    assert w.gateway.polls == [POLL_SLICE, 5 - POLL_SLICE]  # slices, to see an end
    assert w.clock.now() - started <= 5


async def test_a_wait_sees_the_end_of_a_match_that_no_decision_announces() -> None:
    w = world(detail(None))
    w.gateway.on_poll.append(lambda: w.gateway.put(detail("over")))

    waited = await w.player.wait_for_turn(MATCH, 20)

    assert waited.outcome == "match_over"
    assert waited.state.status == "finished"
    assert w.gateway.polls == [POLL_SLICE]  # seen after a slice, not after 20 seconds


async def test_a_wait_never_lasts_beyond_the_longest_poll() -> None:
    w = world(detail(None))
    started = w.clock.now()

    waited = await w.player.wait_for_turn(MATCH, 500)

    assert waited.outcome == "keep_waiting"
    assert sum(w.gateway.polls) == MAX_WAIT
    assert max(w.gateway.polls) == POLL_SLICE
    assert w.clock.now() - started <= MAX_WAIT


async def test_a_negative_wait_is_no_wait() -> None:
    w = world(detail(None))

    await w.player.wait_for_turn(MATCH, -4)

    assert w.gateway.polls == []


async def test_decisions_of_other_matches_do_not_end_or_spin_the_wait() -> None:
    w = world(detail(None))
    w.gateway.put(detail("turn", match_id="m-other"))
    started = w.clock.now()

    waited = await w.player.wait_for_turn(MATCH, 4)

    assert waited.outcome == "keep_waiting"
    assert OTHER_MATCH_PAUSE in w.clock.sleeps
    assert len(w.gateway.polls) <= 4  # a pause between polls, never a busy loop
    assert w.clock.now() - started <= 4


async def test_the_wait_ends_when_the_match_of_the_wait_is_owed_among_others() -> None:
    w = world(detail(None))
    w.gateway.put(detail("turn", match_id="m-other"))
    w.gateway.on_poll.append(lambda: None)
    w.gateway.on_poll.append(lambda: w.gateway.put(detail("turn", turn_id=3)))

    waited = await w.player.wait_for_turn(MATCH, 10)

    assert waited.outcome == "your_turn"


async def test_only_one_wait_polls_at_a_time() -> None:
    w = world(detail(None))
    w.gateway.put(detail(None, match_id="m-two"))

    await asyncio.gather(
        w.player.wait_for_turn(MATCH, 3), w.player.wait_for_turn("m-two", 3)
    )

    assert w.gateway.most_polls_at_once == 1


async def test_a_limit_during_the_wait_is_told_with_the_seconds_to_wait() -> None:
    w = world(detail(None))
    w.gateway.fail("poll", TooManyCallsError("a poll is waiting", retry_after=6.2))

    with pytest.raises(ToolRefusal, match="Wait 7 seconds"):
        await w.player.wait_for_turn(MATCH, 10)


async def test_a_lost_connection_while_reading_is_told_as_such() -> None:
    w = world()
    w.gateway.fail("detail", ConnectionLostError("the server did not answer"))

    with pytest.raises(ToolRefusal, match=r"did not answer\. Try again"):
        await w.player.get_match_state(MATCH)


async def test_the_state_a_wait_returns_is_the_one_the_model_may_answer() -> None:
    w = world(detail("turn", view=state("turn_start", cube=2, cube_owner="me")))

    waited = await w.player.wait_for_turn(MATCH, 3)

    assert waited.state.board is not None
    assert waited.state.board.cube.owner == "you"
