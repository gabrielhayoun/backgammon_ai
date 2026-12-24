"""Which pages may open a match's socket: the allowlist of origins (BG-24).

A browser sends its session cookie with every request to the server, whichever page
makes it. A hostile site could therefore open a match's socket in a visitor's browser
and play with the visitor's session: cross-site WebSocket hijacking. SameSite cookies
do not stop it everywhere, but the ``Origin`` header does: a browser names the page's
origin on every WebSocket handshake, and no page can change it.

So the socket admits a page only when its origin is on the allowlist that the settings
read from ``BG_ALLOWED_ORIGINS``, in the canonical form browsers write. A client that
sends no ``Origin`` at all is not a browser, cannot borrow a visitor's cookie, and is
judged by its cookie alone. The check is a pure function, so that REST can apply the
same allowlist to its unsafe methods when ADR-010 decides to.

>>> allowed = frozenset({"http://localhost:3000"})
>>> admits_origin("http://localhost:3000", allowed), admits_origin("null", allowed)
(True, False)
>>> admits_origin(None, allowed)
True
"""

__all__ = ["admits_origin"]


def admits_origin(origin: str | None, allowed: frozenset[str]) -> bool:
    """Tell whether a socket whose handshake names ``origin`` may open.

    :param origin: The handshake's ``Origin`` header, as sent; ``None`` without one.
    :param allowed: The allowed origins, in canonical form.
    :return: ``True`` without an ``Origin``, or when it is on the allowlist exactly.
    """
    return origin is None or origin in allowed
