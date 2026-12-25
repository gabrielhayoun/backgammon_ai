"""The Bearer header: the one thing that proves who the bot is (BG-51, N002).

The operator issues the token (``backgammon-bots issue``), and the Bot API reads it from
``Authorization: Bearer <token>`` and nowhere else: never a query string, which ends up
in logs, and never a cookie. The SDK builds that header in one place, after checking
that the token is something a header can carry, so that a stray line break from a shell
does not turn into a request that fails for ever.
"""

import re
from typing import Final

from backgammon_bot.errors import TokenRejectedError

__all__ = ["bearer_header"]

_VISIBLE_ASCII: Final = re.compile(r"[\x21-\x7e]+")


def bearer_header(token: str) -> dict[str, str]:
    """Return the ``Authorization`` header that presents ``token``.

    :param token: The bot token, as the operator printed it.
    :raises TokenRejectedError: If the token is empty or holds a character that no token
        has (a space, a line break, anything but visible ASCII). The message never
        repeats the token.
    """
    if not token:
        msg = (
            "no bot token was given: use the token the operator issued with "
            "`backgammon-bots issue`"
        )
        raise TokenRejectedError(msg)
    if _VISIBLE_ASCII.fullmatch(token) is None:
        msg = (
            "the bot token holds a space, a line break or another character that no "
            "token has: copy it again, exactly as the operator printed it"
        )
        raise TokenRejectedError(msg)
    return {"Authorization": f"Bearer {token}"}
