"""Round trips of the storage codec over random walks through matches (BG-35, U008).

A walk creates a match, then sends up to :data:`MAX_STEPS` commands, each drawn among
those the decider accepts from either side, with drawn dice, play ids and resignation
levels. Every event of the walk, and every state after one, must read back equal
through JSON, as ``jsonb`` stores them. A forfeit is never drawn, since it ends the
match at once; the unit tests cover it.

Each example runs the decider dozens of times, so the property runs a twentieth of the
profile's examples, at least 25 (spec BG-35, Q021).
"""

import json
from typing import Final

from hypothesis import given, settings
from hypothesis import strategies as st
from match_builders import DECIDER, FIVE_POINTS, JACOBY, MONEY, ONE_POINT, THREE_POINTS
from strategies import dice_rolls

from backgammon_engine import (
    AcceptResignation,
    Command,
    CreateMatch,
    Dice,
    DropDouble,
    Event,
    IllegalCommandError,
    MatchSettings,
    MatchState,
    OfferDouble,
    OfferResignation,
    PlayId,
    RejectResignation,
    Roll,
    SeatId,
    Side,
    StartGame,
    SubmitPlay,
    TakeDouble,
    WinLevel,
    legal_plays,
)
from backgammon_server.infrastructure.postgres.codec import (
    decode_event,
    decode_state,
    encode_event,
    encode_state,
)

EXAMPLES: Final = max(25, settings().max_examples // 20)
"""A twentieth of the active profile's examples, at least 25."""

MAX_STEPS: Final = 40
"""The most commands a walk sends after creating its match."""

WALK_SETTINGS: Final[tuple[MatchSettings, ...]] = (
    FIVE_POINTS,
    THREE_POINTS,
    ONE_POINT,
    MONEY,
    JACOBY,
)
"""Matches of 5, 3 and 1 points, and money sessions with and without Jacoby."""


def accepted(state: MatchState, command: Command) -> bool:
    """Tell whether the decider accepts ``command`` in ``state``."""
    try:
        DECIDER.decide(state, command)
    except IllegalCommandError:
        return False
    return True


def options(state: MatchState, dice: Dice) -> list[Command]:
    """Return the commands the decider accepts now, from either side, with ``dice``.

    A play is represented by play 0 and a resignation by a single game: the decider
    accepts them exactly when it accepts their kind at all.
    """
    commands: list[Command] = [StartGame(opening=dice)]
    for side in Side:
        commands += [
            Roll(side=side, dice=dice),
            SubmitPlay(side=side, play_id=PlayId(0)),
            OfferDouble(side=side),
            TakeDouble(side=side),
            DropDouble(side=side),
            OfferResignation(side=side, level=WinLevel.SINGLE),
            AcceptResignation(side=side),
            RejectResignation(side=side),
        ]
    return [command for command in commands if accepted(state, command)]


def with_drawn_arguments(
    draw: st.DrawFn, command: Command, state: MatchState
) -> Command:
    """Draw the play id of a play, or the level of a resignation; keep the rest."""
    match command:
        case SubmitPlay(side=side):
            game = state.game
            assert game is not None
            assert game.dice is not None
            count = len(legal_plays(game.board, side, game.dice))
            return SubmitPlay(
                side=side, play_id=PlayId(draw(st.integers(0, count - 1)))
            )
        case OfferResignation(side=side):
            return OfferResignation(side=side, level=draw(st.sampled_from(WinLevel)))
        case _:
            return command


@st.composite
def match_walks(draw: st.DrawFn) -> list[tuple[Event, MatchState]]:
    """Draw a walk through a match: every event, with the state after it."""
    command: Command = CreateMatch(
        settings=draw(st.sampled_from(WALK_SETTINGS)),
        white=SeatId("u-alice"),
        black=SeatId("bot-random"),
    )
    state: MatchState | None = None
    walk: list[tuple[Event, MatchState]] = []
    for _ in range(MAX_STEPS + 1):
        for event in DECIDER.decide(state, command):
            state = DECIDER.evolve(state, event)
            walk.append((event, state))
        assert state is not None
        choices = options(state, draw(dice_rolls))
        if not choices:
            break
        command = with_drawn_arguments(draw, draw(st.sampled_from(choices)), state)
    return walk


def through_json(value: object) -> object:
    """Return ``value`` as ``jsonb`` gives it back: dumped to text, then loaded."""
    loaded: object = json.loads(json.dumps(value))
    return loaded


@settings(max_examples=EXAMPLES, deadline=None)
@given(walk=match_walks())
def test_every_event_and_state_of_a_match_reads_back_equal(
    walk: list[tuple[Event, MatchState]],
) -> None:
    for event, state in walk:
        encoded = encode_event(event)
        payload = through_json(encoded.payload)
        assert (
            decode_event(encoded.event_type, encoded.schema_version, payload) == event
        )
        assert decode_state(through_json(encode_state(state))) == state
