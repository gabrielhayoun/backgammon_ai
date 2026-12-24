"""The bot use cases wired as the composition root wires them, for the tests (BG-49).

The tests import this module as ``server_bots``. A :class:`BotRig` holds a real
in-memory database seeded with the users of ``server_builders`` (the Random bot among
them, which is the built-in bot), a manual clock, counted ids and the real token source:
making a token is a pure function of the operating system's randomness, so no fake
stands in for it.
"""

from collections.abc import Callable

from server_builders import NOW, RANDOM, USERS
from server_fakes import CountingIds, ManualClock

from backgammon_server.application.operator_bots import (
    IssueBotToken,
    ListBots,
    RegisterBot,
    RevokeBotToken,
)
from backgammon_server.application.ports import TokenSource, UnitOfWorkFactory
from backgammon_server.application.verify_bot_token import VerifyBotToken
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.tokens import RandomTokenSource


class BotRig:
    """The operator's use cases and the verifier over one in-memory database.

    :param tokens: The token source; the real one by default.
    :param wrap: Makes the unit of work factory the use cases write through from the
        database's own, to watch or to bend it; the database's own by default.
    """

    def __init__(
        self,
        *,
        tokens: TokenSource | None = None,
        wrap: Callable[[UnitOfWorkFactory], UnitOfWorkFactory] | None = None,
    ) -> None:
        self.database = InMemoryDatabase(users=USERS)
        self.clock = ManualClock(NOW)
        self.ids = CountingIds()
        self.tokens = RandomTokenSource() if tokens is None else tokens
        factory: UnitOfWorkFactory = self.database.unit_of_work
        self.unit_of_work = factory if wrap is None else wrap(factory)
        self.built_in = frozenset({RANDOM.id})
        self.register_bot = RegisterBot(
            unit_of_work=self.unit_of_work, clock=self.clock, ids=self.ids
        )
        self.issue_bot_token = IssueBotToken(
            unit_of_work=self.unit_of_work,
            clock=self.clock,
            ids=self.ids,
            tokens=self.tokens,
            built_in=self.built_in,
        )
        self.list_bots = ListBots(
            unit_of_work=self.unit_of_work, built_in=self.built_in
        )
        self.revoke_bot_token = RevokeBotToken(
            unit_of_work=self.unit_of_work, clock=self.clock
        )
        self.verify_bot_token = VerifyBotToken(
            unit_of_work=self.unit_of_work, clock=self.clock, tokens=self.tokens
        )
