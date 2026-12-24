"""Checked reads of stored values: the columns of rows, and the JSON of the codec.

What a database hands back is typed by its columns, and what JSON holds by its text;
neither is typed for mypy. Each reader here takes a value as an ``object``, checks it,
and returns it with its precise type, or raises :class:`CodecError` naming where the
value was read. The codec and the row mapping read everything through them, so a
damaged row or payload fails loudly instead of building a wrong value, and no ``Any``
reaches the code (PY109).

>>> as_int(3, "the score's white")
3
>>> try:
...     as_int(True, "the score's white")
... except CodecError as error:
...     print(error)
the score's white: expected a whole number, not bool
"""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from enum import Enum

__all__ = [
    "CodecError",
    "as_bool",
    "as_int",
    "as_member",
    "as_moment",
    "as_object",
    "as_optional_text",
    "as_sequence",
    "as_text",
    "field",
]


class CodecError(ValueError):
    """Stored data that cannot be read back.

    An unknown event type or schema version, a missing or malformed value, or a value
    that the engine or the application refuses.
    """


def field(data: Mapping[str, object], key: str, where: str) -> object:
    """Return the value of ``key`` in ``data``.

    :param data: A JSON object or a row.
    :param key: The key to read.
    :param where: What ``data`` is, for the message.
    :raises CodecError: If ``data`` has no ``key``.
    """
    if key not in data:
        msg = f"{where} has no {key!r}"
        raise CodecError(msg)
    return data[key]


def as_object(value: object, where: str) -> Mapping[str, object]:
    """Return ``value`` as a JSON object.

    :param value: The value read.
    :param where: Where it was read, for the message.
    :raises CodecError: If it is not an object with text keys.
    """
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise _unexpected(value, "an object", where)
    return value


def as_sequence(value: object, where: str) -> Sequence[object]:
    """Return ``value`` as a JSON list.

    :param value: The value read.
    :param where: Where it was read, for the message.
    :raises CodecError: If it is neither a list nor a tuple.
    """
    if not isinstance(value, list | tuple):
        raise _unexpected(value, "a list", where)
    return value


def as_text(value: object, where: str) -> str:
    """Return ``value`` as text.

    :param value: The value read.
    :param where: Where it was read, for the message.
    :raises CodecError: If it is not text.
    """
    if not isinstance(value, str):
        raise _unexpected(value, "text", where)
    return value


def as_optional_text(value: object, where: str) -> str | None:
    """Return ``value`` as text, or ``None`` for null.

    :param value: The value read.
    :param where: Where it was read, for the message.
    :raises CodecError: If it is neither text nor null.
    """
    if value is not None and not isinstance(value, str):
        raise _unexpected(value, "text or null", where)
    return value


def as_int(value: object, where: str) -> int:
    """Return ``value`` as a whole number; ``true`` and ``false`` are not numbers.

    :param value: The value read.
    :param where: Where it was read, for the message.
    :raises CodecError: If it is not a whole number.
    """
    if not isinstance(value, int) or isinstance(value, bool):
        raise _unexpected(value, "a whole number", where)
    return value


def as_bool(value: object, where: str) -> bool:
    """Return ``value`` as ``True`` or ``False``; numbers are not booleans.

    :param value: The value read.
    :param where: Where it was read, for the message.
    :raises CodecError: If it is not a boolean.
    """
    if not isinstance(value, bool):
        raise _unexpected(value, "true or false", where)
    return value


def as_moment(value: object, where: str) -> datetime:
    """Return ``value`` as a time in UTC, whatever zone it was read in.

    :param value: The value read.
    :param where: Where it was read, for the message.
    :raises CodecError: If it is not a timezone-aware time.
    """
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise _unexpected(value, "a time with its time zone", where)
    return value.astimezone(UTC)


def as_member[E: Enum](kind: type[E], value: object, where: str) -> E:
    """Return the member of ``kind`` whose value is ``value``.

    :param kind: An enum whose values are text, such as ``Side``.
    :param value: The value read.
    :param where: Where it was read, for the message.
    :raises CodecError: If no member has that value; the message lists the values.
    """
    for member in kind:
        if member.value == value:
            return member
    known = ", ".join(repr(member.value) for member in kind)
    msg = f"{where}: expected one of {known}, not {value!r}"
    raise CodecError(msg)


def _unexpected(value: object, expected: str, where: str) -> CodecError:
    """Return the error for a value of the wrong type; it names the type only."""
    found = "null" if value is None else type(value).__name__
    return CodecError(f"{where}: expected {expected}, not {found}")
