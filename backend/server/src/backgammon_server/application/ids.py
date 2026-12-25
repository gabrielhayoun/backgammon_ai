"""The ids of the application: users, sessions, bot tokens, matches, commands and turns.

Each id is a :class:`typing.NewType`, so mypy keeps them apart at no runtime cost
(PY105). User, session, match and command ids are opaque strings: they cross the wire
and the database unchanged, and the protocol validates their format at the edge. A turn
id is a number.

The server's :data:`MatchId` names a match on the platform. It is not the engine's
``backgammon_engine.MatchId``, GNU Backgammon's 12-character Match ID; code that needs
both imports the engine's as ``GnubgMatchId``.
"""

from typing import NewType

__all__ = [
    "BotTokenId",
    "CmdId",
    "MatchId",
    "SessionId",
    "TokenHash",
    "TurnId",
    "UserId",
]

UserId = NewType("UserId", str)
"""A user: a guest or a bot. Bots are users too, so seats, history and ratings work the
same way for everyone."""

SessionId = NewType("SessionId", str)
"""A browser session's id: the opaque, unguessable value of the session cookie. It is a
secret, so a store never keeps it: it keeps its :data:`TokenHash` (ADR-010)."""

BotTokenId = NewType("BotTokenId", str)
"""A bot token: the row's own id, which is not a secret and not the token itself."""

TokenHash = NewType("TokenHash", str)
"""The SHA-256 digest of a secret, in lower-case hexadecimal: a bot token's or a session
id's, and all a store keeps of either."""

MatchId = NewType("MatchId", str)
"""A match on the platform."""

CmdId = NewType("CmdId", str)
"""A command, named by its sender: a UUIDv7 that a client creates before the first send.

A match records each command id once, so a command sent again is recognised and answered
as a duplicate instead of being applied twice (ADR-005)."""

TurnId = NewType("TurnId", int)
"""The decision a command acts on: the match's version, the ``seq`` of its last event,
when the decision was issued.

Every accepted command appends at least one event, so each decision gets a new turn id,
and a command that carries an older one is stale: it was meant for a decision that has
already been taken (ADR-005)."""
