"""Command ids: every command a bot sends carries a new UUIDv7 (BG-51, F002).

The server applies a ``cmd_id`` once: a command sent again, after a lost answer, is
acknowledged as a duplicate and changes nothing (ADR-005). So a bot makes the id
before it first sends the command, and keeps it for every resend. Python 3.13 has no
``uuid.uuid7()``, so :func:`uuid7` makes one.

>>> uuid7().version
7
"""

import os
import time
from uuid import UUID

__all__ = ["uuid7"]

_MS_MASK = (1 << 48) - 1
_RAND_A_MASK = (1 << 12) - 1
_RAND_B_MASK = (1 << 62) - 1


def uuid7(*, now_ms: int | None = None, entropy: bytes | None = None) -> UUID:
    """Make a UUIDv7: 48 bits of Unix milliseconds, then 74 random bits.

    The id is the layout of RFC 9562: the time, the version 7, 12 random bits, the RFC
    variant, 62 random bits. Two ids made in the same millisecond are not ordered.

    :param now_ms: The time in Unix milliseconds; the clock's by default.
    :param entropy: At least 10 random bytes; the operating system's by default. Tests
        pass both, to make an id they can predict.
    :return: A version 7 UUID that the protocol's ``CommandId`` accepts.
    """
    milliseconds = (
        time.time_ns() // 1_000_000 if now_ms is None else now_ms
    ) & _MS_MASK
    random_bytes = os.urandom(10) if entropy is None else entropy
    rand_a = int.from_bytes(random_bytes[:2]) & _RAND_A_MASK
    rand_b = int.from_bytes(random_bytes[2:10]) & _RAND_B_MASK
    value = milliseconds << 80 | 0x7 << 76 | rand_a << 64 | 0b10 << 62 | rand_b
    return UUID(int=value)
