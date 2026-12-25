"""Abuse limits at the edge: counting a call, and naming a client (BG-50, BG-52).

The application owns the :class:`~backgammon_server.application.RateLimiter` port and
the error a refusal raises; the delivery layer knows whose call it is. :func:`admit`
counts one call under a key and turns a refusal into a
:class:`~backgammon_server.application.RateLimitedError`, which the API answers 429 with
``Retry-After``; :func:`client_key` names a client by its address.

The address is the one the connection reports, and nothing else: the API never reads
``X-Forwarded-For``, which any client can write. Behind a reverse proxy, uvicorn
replaces the address by the forwarded one for the proxies the operator trusts
(``FORWARDED_ALLOW_IPS``), and this module sees the result. An IPv4-mapped IPv6 address
counts as the IPv4 one, and the addresses of one IPv6 ``/64`` share a key: a subscriber
holds at least a ``/64`` and can pick any address in it.

>>> client_key("203.0.113.7"), client_key("::ffff:203.0.113.7")
('203.0.113.7', '203.0.113.7')
>>> client_key("2001:db8:1:2:aaaa:bbbb:cccc:dddd")
'2001:db8:1:2::/64'
>>> client_key(None), client_key("not an address")
('unknown', 'unknown')
"""

import ipaddress
import math
from typing import Final

from backgammon_server.application import RateLimitedError, RateLimiter

__all__ = ["UNKNOWN_CLIENT", "admit", "client_key"]

UNKNOWN_CLIENT: Final = "unknown"
"""The key of every client whose address is unknown, such as a Unix socket's: they share
one limit."""

_IPV6_PREFIX: Final = 64
"""How many leading bits of an IPv6 address name a client."""


def admit(limiter: RateLimiter, key: str, *, what: str) -> None:
    """Count one call under ``key``, or refuse it.

    :param limiter: The limit; each limit is an instance of its own.
    :param key: Whose calls are counted together: an address, a user's id, a token's id.
    :param what: What is limited, for the message: ``calls with this bot token``.
    :raises RateLimitedError: If ``key`` made all the calls the limit allows lately; the
        call is not counted, and ``retry_after`` says how long to wait.
    """
    wait = limiter.acquire(key)
    if wait is not None:
        seconds = max(1, math.ceil(wait.total_seconds()))
        msg = f"too many {what}: call again in {seconds} s"
        raise RateLimitedError(msg, retry_after=wait)


def client_key(host: str | None) -> str:
    """Return the key that counts a client's calls together.

    :param host: The address the connection reports; ``None`` when it reports none.
    :return: The IPv4 address, the IPv6 ``/64`` it belongs to, or
        :data:`UNKNOWN_CLIENT`.
    """
    if host is None:
        return UNKNOWN_CLIENT
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return UNKNOWN_CLIENT
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        network = ipaddress.IPv6Network((address, _IPV6_PREFIX), strict=False)
        return str(network)
    return str(address)
