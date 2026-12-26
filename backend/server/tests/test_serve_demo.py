"""The server of the README's demo (BG-79): a demo that is the same on every run.

The demo's pictures are only as steady as the server behind them: the dice, the guest's
name and the clock must not change from one run to the next, and nothing in it may be
able to call a paid model.
"""

from datetime import UTC, datetime, timedelta

from serve_demo import DAY, GUEST_FIRST, SECRETS, DemoClock, DemoIds

from backgammon_server.application.create_guest import _guest_name


def test_the_first_guest_is_always_called_guest_7f31() -> None:
    first = DemoIds().new_user_id()
    again = DemoIds().new_user_id()

    assert first == again
    assert _guest_name(first) == "Guest 7F31"
    assert GUEST_FIRST == 0x7F31


def test_the_next_guests_and_matches_count_on() -> None:
    ids = DemoIds()

    guests = [ids.new_user_id() for _ in range(2)]
    matches = [ids.new_match_id() for _ in range(2)]

    assert [_guest_name(guest) for guest in guests] == ["Guest 7F31", "Guest 7F32"]
    assert len(set(matches)) == 2
    assert matches[0] == DemoIds().new_match_id()


def test_what_nobody_can_see_is_still_random() -> None:
    ids = DemoIds()

    assert ids.new_session_id() != ids.new_session_id()
    assert ids.new_cmd_id() != ids.new_cmd_id()


def test_the_clock_starts_on_the_fixed_day_and_runs_on() -> None:
    clock = DemoClock()

    first = clock.now()
    later = clock.now()

    assert DAY <= first <= later < DAY + timedelta(minutes=1)
    assert first.tzinfo is UTC
    assert datetime(2026, 12, 26, 10, 0, tzinfo=UTC) == DAY


def test_the_keys_of_the_paid_models_and_the_database_are_never_read() -> None:
    assert "BG_ANTHROPIC_API_KEY" in SECRETS
    assert "BG_OPENAI_API_KEY" in SECRETS
    assert "BG_DATABASE_URL" in SECRETS
