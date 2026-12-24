"""The composition root: every use case wired by hand, with production adapters."""

import uuid
from datetime import UTC, datetime, timedelta

from server_builders import FIVE_POINTS, NOW, run_async
from server_fakes import CountingIds, ManualClock

from backgammon_engine import MatchCreated, OpeningRolled, PlayId
from backgammon_server.application import (
    AgainstBot,
    ChoosePlay,
    CmdId,
    HotSeat,
    MatchId,
    NewMatch,
    Player,
    RecordedEvent,
    Role,
    StartNextGame,
    TurnCommand,
    TurnId,
    User,
    UserKind,
)
from backgammon_server.infrastructure.dice import SeededDiceSource
from backgammon_server.main import (
    RANDOM_BOT_ID,
    Application,
    build_application,
    built_in_bots,
)


class Listener:
    def __init__(self) -> None:
        self.received: list[tuple[MatchId, tuple[RecordedEvent, ...]]] = []

    async def on_events(
        self, match_id: MatchId, events: tuple[RecordedEvent, ...]
    ) -> None:
        self.received.append((match_id, events))


def test_the_built_in_bots_are_the_random_bot_user() -> None:
    assert built_in_bots(NOW) == (
        User(
            id=RANDOM_BOT_ID,
            kind=UserKind.BOT,
            display_name="Random",
            roles=frozenset({Role.PLAYER}),
            created_at=NOW,
        ),
    )


@run_async
async def test_a_guest_plays_the_random_bot_through_the_wired_use_cases() -> None:
    app = build_application(
        dice=SeededDiceSource(2026), clock=ManualClock(NOW), ids=CountingIds()
    )
    listener = Listener()
    app.events.add_listener(listener)

    guest = await app.create_guest.execute()
    alice = await app.resolve_principal.execute(guest.session.id)
    started = await app.start_match.execute(
        alice,
        NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=RANDOM_BOT_ID)),
    )
    opened = await app.handle_turn_command.execute(
        alice,
        TurnCommand(
            match_id=started.match_id,
            cmd_id=CmdId("c-1"),
            turn_id=started.turn_id,
            action=StartNextGame(),
        ),
    )
    snapshot = await app.get_match_snapshot.execute(alice, started.match_id)

    assert (guest.principal.user_id, started.match_id) == ("user-1", "match-1")
    assert started.black == Player(
        user_id=RANDOM_BOT_ID, display_name="Random", kind=UserKind.BOT
    )
    assert isinstance(opened.events[-1].event, OpeningRolled)
    assert (snapshot.state, snapshot.version) == (opened.state, opened.version)
    assert [type(events[0].event) for _, events in listener.received] == [
        MatchCreated,
        type(opened.events[0].event),
    ]


@run_async
async def test_seeded_dice_make_the_wired_server_reproducible() -> None:
    async def opening(seed: int) -> tuple[RecordedEvent, ...]:
        app = build_application(
            dice=SeededDiceSource(seed), clock=ManualClock(NOW), ids=CountingIds()
        )
        guest = await app.create_guest.execute()
        started = await app.start_match.execute(
            guest.principal, NewMatch(settings=FIVE_POINTS, opponent=HotSeat())
        )
        outcome = await app.handle_turn_command.execute(
            guest.principal,
            TurnCommand(
                match_id=started.match_id,
                cmd_id=CmdId("c-1"),
                turn_id=TurnId(1),
                action=StartNextGame(),
            ),
        )
        return outcome.events

    assert await opening(7) == await opening(7)


@run_async
async def test_by_default_the_server_uses_random_ids_and_the_system_clock() -> None:
    app: Application = build_application()
    before = datetime.now(UTC)

    guest = await app.create_guest.execute()

    assert uuid.UUID(guest.principal.user_id).version == 4
    assert len(guest.session.id) >= 43
    assert before <= guest.session.created_at <= datetime.now(UTC)
    assert guest.session.expires_at - guest.session.created_at == timedelta(days=30)


@run_async
async def test_by_default_the_server_draws_its_own_dice() -> None:
    app = build_application()
    guest = await app.create_guest.execute()
    started = await app.start_match.execute(
        guest.principal, NewMatch(settings=FIVE_POINTS, opponent=HotSeat())
    )

    opened = await app.handle_turn_command.execute(
        guest.principal,
        TurnCommand(
            match_id=started.match_id,
            cmd_id=CmdId("c-1"),
            turn_id=started.turn_id,
            action=StartNextGame(),
        ),
    )
    played = await app.handle_turn_command.execute(
        guest.principal,
        TurnCommand(
            match_id=started.match_id,
            cmd_id=CmdId("c-2"),
            turn_id=opened.turn_id,
            action=ChoosePlay(play_id=PlayId(0)),
        ),
    )

    assert played.version > opened.version
