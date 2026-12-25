"""The history's page cursor, as the text a client sends back (spec BG-44, U008)."""

import base64
from datetime import UTC, datetime, timedelta, timezone

import pytest
from hypothesis import given
from hypothesis import strategies as st

from backgammon_protocol import IDENTIFIER_PATTERN, MAX_CURSOR_LENGTH
from backgammon_server.api.cursors import checked_cursor, decode_cursor, encode_cursor
from backgammon_server.application import HistoryCursor, MatchId

CURSOR = HistoryCursor(
    started_at=datetime(2026, 12, 24, 12, 0, 0, 123456, tzinfo=UTC),
    match_id=MatchId("0b7a9a5e-4c8e-4ab0-9d39-2f5f0b9e8a10"),
)


def text_of(plain: str) -> str:
    """Return the URL-safe base64 of ``plain``, without padding."""
    return base64.urlsafe_b64encode(plain.encode()).decode().rstrip("=")


def test_a_cursor_reads_back_as_it_was_written() -> None:
    assert decode_cursor(encode_cursor(CURSOR)) == CURSOR


def test_a_cursor_is_url_safe_text_that_fits_the_protocols_bound() -> None:
    text = encode_cursor(CURSOR)

    assert text.isascii()
    assert not set(text) & set("+/= ")
    assert 1 <= len(text) <= MAX_CURSOR_LENGTH


def test_a_time_in_another_zone_reads_back_as_the_same_moment_in_utc() -> None:
    east = timezone(timedelta(hours=9))
    cursor = HistoryCursor(
        started_at=CURSOR.started_at.astimezone(east), match_id=CURSOR.match_id
    )

    assert decode_cursor(encode_cursor(cursor)) == CURSOR


@given(
    moment=st.datetimes(timezones=st.just(UTC)),
    match_id=st.from_regex(IDENTIFIER_PATTERN, fullmatch=True),
)
def test_any_cursor_reads_back_as_it_was_written(
    moment: datetime, match_id: str
) -> None:
    cursor = HistoryCursor(started_at=moment, match_id=MatchId(match_id))

    assert decode_cursor(encode_cursor(cursor)) == cursor


@pytest.mark.parametrize(
    "text",
    [
        "",
        "not a cursor!",
        "bm9wZQ",
        text_of("2026-12-24T12:00:00+00:00"),
        text_of("2026-12-24T12:00:00|m-1"),
        text_of("yesterday|m-1"),
        text_of("2026-12-24T12:00:00+00:00|"),
        text_of("2026-12-24T12:00:00+00:00|not an id"),
        text_of("2026-12-24T12:00:00+00:00|é"),
        "w6k",
    ],
    ids=[
        "empty",
        "not-base64",
        "garbage",
        "no-id",
        "no-zone",
        "no-time",
        "empty-id",
        "bad-id",
        "non-ascii-id",
        "not-ascii",
    ],
)
def test_a_text_the_api_did_not_write_is_refused_without_being_echoed(
    text: str,
) -> None:
    with pytest.raises(ValueError, match="not one this API gave") as refused:
        decode_cursor(text)

    assert text not in str(refused.value) or text == ""


def test_the_checker_of_a_cursor_parameter_returns_a_cursor_as_it_is() -> None:
    text = encode_cursor(CURSOR)

    assert checked_cursor(text) == text


def test_the_checker_of_a_cursor_parameter_refuses_what_this_api_did_not_write() -> (
    None
):
    with pytest.raises(ValueError, match="not one this API gave"):
        checked_cursor("not-a-cursor")
