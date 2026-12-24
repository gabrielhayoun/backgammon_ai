"""Bot tokens: made from the operating system's randomness, hashed with SHA-256.

A token is ``bgb_`` and 43 URL-safe characters, the encoding of 32 random bytes (256
bits) from :mod:`secrets`. The prefix is what secret scanners look for: a token that
leaks into a repository or a log is found, and revoked. The store keeps the SHA-256
digest of the whole token and the first 12 characters, 8 of them random, which the
operator reads in a listing. A fast hash suits a secret with this much entropy: nothing
can be guessed from the digest, and a slow password hash would only cost every request
(ADR-010).

>>> source = RandomTokenSource()
>>> token = source.new_token()
>>> token.secret.startswith("bgb_"), len(token.secret), len(token.prefix)
(True, 47, 12)
>>> source.fingerprint(token.secret) == token.token_hash
True
>>> source.fingerprint("not a token") is None
True
"""

import hashlib
import re
import secrets
from typing import Final

from backgammon_server.application.bot_tokens import NewToken
from backgammon_server.application.ids import TokenHash

__all__ = [
    "DISPLAY_PREFIX_LENGTH",
    "TOKEN_BYTES",
    "TOKEN_PREFIX",
    "RandomTokenSource",
]

TOKEN_PREFIX: Final = "bgb_"  # noqa: S105
"""What every token starts with, so that a secret scanner can recognise a leak."""

TOKEN_BYTES: Final = 32
"""The randomness of a token, in bytes: 256 bits, 43 URL-safe characters."""

DISPLAY_PREFIX_LENGTH: Final = 12
"""How much of a token is stored in the clear: ``bgb_`` and 8 random characters."""

_SHAPE: Final = re.compile(rf"{TOKEN_PREFIX}[A-Za-z0-9_-]{{43}}", re.ASCII)
"""What a token this source makes looks like, and nothing else."""


class RandomTokenSource:
    """Makes bot tokens from :mod:`secrets` and hashes presented ones with SHA-256."""

    __slots__ = ()

    def new_token(self) -> NewToken:
        """Make a new token: its secret, its display prefix and its digest."""
        secret = TOKEN_PREFIX + secrets.token_urlsafe(TOKEN_BYTES)
        return NewToken(
            secret=secret,
            prefix=secret[:DISPLAY_PREFIX_LENGTH],
            token_hash=_digest(secret),
        )

    def fingerprint(self, presented: str) -> TokenHash | None:
        """Return the digest of a presented token, or ``None`` if it cannot be one.

        :param presented: What the client sent as its Bearer token.
        :return: ``None`` for any text that is not exactly a token's shape: the prefix,
            then 43 URL-safe ASCII characters, with nothing before or after. Such a
            text is never hashed.
        """
        if _SHAPE.fullmatch(presented) is None:
            return None
        return _digest(presented)


def _digest(secret: str) -> TokenHash:
    """Return the SHA-256 of a token's ASCII text, in lower-case hexadecimal."""
    return TokenHash(hashlib.sha256(secret.encode("ascii")).hexdigest())
