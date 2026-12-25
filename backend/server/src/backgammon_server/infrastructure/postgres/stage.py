"""The writes a PostgreSQL unit of work has made and not committed yet (ADR-009).

A unit of work keeps its writes here until it commits, then writes them all in one
transaction. Its repositories read the stage before the database, so the unit of work
reads its own writes, while no other unit of work sees them; and no write reaches a
unique key of the database before the commit, so the first unit of work to commit
wins, as the ports promise and the in-memory store does.
"""

from dataclasses import dataclass
from datetime import datetime

from backgammon_server.application.bot_tokens import BotToken
from backgammon_server.application.identity import Session, User
from backgammon_server.application.ids import (
    BotTokenId,
    CmdId,
    MatchId,
    TokenHash,
    UserId,
)
from backgammon_server.application.matches import MatchRecord, RecordedEvent

__all__ = ["Stage", "StagedAppend"]


@dataclass(frozen=True, slots=True, kw_only=True)
class StagedAppend:
    """The events one ``append`` staged: a command's, or a match's creation.

    :param match_id: The match.
    :param cmd_id: The command that caused them; ``None`` for ``MatchCreated``.
    :param events: The events, numbered.
    """

    match_id: MatchId
    cmd_id: CmdId | None
    events: tuple[RecordedEvent, ...]


class Stage:
    """The uncommitted writes of one unit of work."""

    __slots__ = (
        "appends",
        "bot_tokens",
        "new_matches",
        "session_extensions",
        "sessions",
        "token_revocations",
        "token_uses",
        "updated_matches",
        "users",
    )

    def __init__(self) -> None:
        """Start with nothing staged."""
        self.users: dict[UserId, User] = {}
        self.sessions: dict[TokenHash, Session] = {}
        self.session_extensions: dict[TokenHash, datetime] = {}
        self.bot_tokens: dict[BotTokenId, BotToken] = {}
        self.token_revocations: dict[BotTokenId, datetime] = {}
        self.token_uses: dict[BotTokenId, datetime] = {}
        self.new_matches: dict[MatchId, MatchRecord] = {}
        self.updated_matches: dict[MatchId, MatchRecord] = {}
        self.appends: list[StagedAppend] = []

    def clear(self) -> None:
        """Drop every staged write."""
        self.users.clear()
        self.sessions.clear()
        self.session_extensions.clear()
        self.bot_tokens.clear()
        self.token_revocations.clear()
        self.token_uses.clear()
        self.new_matches.clear()
        self.updated_matches.clear()
        self.appends.clear()

    def match(self, match_id: MatchId) -> MatchRecord | None:
        """Return the match's staged row, updated or new, if any."""
        return self.updated_matches.get(match_id) or self.new_matches.get(match_id)

    def events(self, match_id: MatchId) -> tuple[RecordedEvent, ...]:
        """Return the match's staged events, in order."""
        return tuple(
            event
            for staged in self.appends
            if staged.match_id == match_id
            for event in staged.events
        )

    def version(self, match_id: MatchId) -> int | None:
        """Return the ``seq`` of the match's last staged event, if any."""
        events = self.events(match_id)
        return events[-1].seq if events else None

    def command(self, match_id: MatchId, cmd_id: CmdId) -> StagedAppend | None:
        """Return the append that staged ``cmd_id`` in the match, if any."""
        for staged in self.appends:
            if staged.match_id == match_id and staged.cmd_id == cmd_id:
                return staged
        return None
