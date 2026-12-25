"""The page cursor of the history, as text a client sends back (spec BG-44, Q002).

A :class:`~backgammon_server.application.history.HistoryCursor` names the last match
of a page by its start time and id. On the wire it is opaque: URL-safe base64 of the
ISO time and the id, which a client never builds or reads, only sends back as it got it.
Nothing in it is secret, and a forged one only starts a page elsewhere in the caller's
own matches; but a malformed one is refused, so that a mistake shows.

>>> from datetime import UTC, datetime
>>> cursor = HistoryCursor(
...     started_at=datetime(2026, 12, 24, 12, tzinfo=UTC), match_id=MatchId("m-1")
... )
>>> text = encode_cursor(cursor)
>>> text
'MjAyNi0xMi0yNFQxMjowMDowMCswMDowMHxtLTE'
>>> decode_cursor(text) == cursor
True
"""

import base64
import binascii
import re
from datetime import UTC, datetime
from typing import Final

from backgammon_protocol import IDENTIFIER_PATTERN
from backgammon_server.application import HistoryCursor, MatchId

__all__ = ["checked_cursor", "decode_cursor", "encode_cursor"]

_ALPHABET: Final = re.compile(r"[A-Za-z0-9_-]+")
_MATCH_ID: Final = re.compile(IDENTIFIER_PATTERN)
_SEPARATOR: Final = "|"


def encode_cursor(cursor: HistoryCursor) -> str:
    """Return the text a client sends back to ask for the page after ``cursor``.

    :param cursor: Where the page ends.
    """
    plain = f"{cursor.started_at.isoformat()}{_SEPARATOR}{cursor.match_id}"
    return base64.urlsafe_b64encode(plain.encode("ascii")).decode("ascii").rstrip("=")


def decode_cursor(text: str) -> HistoryCursor:
    """Return the cursor ``text`` stands for.

    :param text: What :func:`encode_cursor` wrote.
    :raises ValueError: If it is not such a text; the message does not echo it.
    """
    try:
        if _ALPHABET.fullmatch(text) is None:
            raise ValueError
        plain = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)).decode("ascii")
        started, separator, match_id = plain.partition(_SEPARATOR)
        moment = datetime.fromisoformat(started)
        if not separator or moment.tzinfo is None or not _MATCH_ID.fullmatch(match_id):
            raise ValueError
    except (ValueError, binascii.Error):
        msg = "the cursor is not one this API gave: send back a next_cursor as it is"
        raise ValueError(msg) from None
    return HistoryCursor(started_at=moment.astimezone(UTC), match_id=MatchId(match_id))


def checked_cursor(text: str) -> str:
    """Return ``text`` if it is a cursor this API wrote; else refuse the request.

    It is the validator of a page route's ``cursor`` parameter: a mistake shows as a 422
    instead of a page that starts somewhere else.

    :param text: The ``cursor`` query parameter.
    :raises ValueError: If it is not a cursor this API gave.
    """
    decode_cursor(text)
    return text
