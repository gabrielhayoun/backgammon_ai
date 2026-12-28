"""The server wired over fake paid-model clients, for the tests of Claude and ChatGPT.

The :class:`Rig` is the real composition root over one in-memory database, a manual
clock and seeded dice, with a fake client for each provider (BG-65, BG-84): it starts a
match against a paid bot as a guest, plays it to the end through the match sessions, and
flips the operator's live switch as ``backgammon-bots llm`` does. No test that uses it
reaches the network.
"""

import asyncio
from datetime import UTC, datetime
from typing import Final, override

from ai_test_claude import answer_text, listed_plays, reply
from server_builders import ONE_POINT
from server_fakes import CountingIds, ManualClock
from server_sessions import ScriptedPerson, play_client_seat

from backgammon_ai.llm.client import LlmClient, LlmReply, LlmRequest, TokenUsage
from backgammon_ai.llm.settings import DEFAULT_MODEL
from backgammon_engine import Phase
from backgammon_server.application import (
    LLM_KILL_SWITCH,
    SWITCH_REFRESH,
    AgainstBot,
    FallbackNotice,
    MatchId,
    NewMatch,
    OperatorSetting,
    UserId,
)
from backgammon_server.infrastructure.dice import SeededDiceSource
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.ratings import Ratings
from backgammon_server.infrastructure.settings import Settings
from backgammon_server.main import (
    Application,
    build_application,
    shutdown_application,
    start_application,
)

__all__ = ["NOW", "CostlyClient", "LastPlayGpt", "Rig", "said_in"]

NOW: Final = datetime(2026, 12, 25, 12, 0, tzinfo=UTC)


class CostlyClient(LlmClient):
    """Chooses the last play, and bills a call of ``output_tokens`` of output.

    By default two-tenths of a dollar a call, as Opus: the reply names the model that
    answers, which is the one asked unless ``model`` says another.

    :param model: The model the reply names; Opus, the default model, when ``None``.
    :param output_tokens: The output tokens each reply is billed for.
    """

    def __init__(
        self, *, model: str | None = None, output_tokens: int = 10_000
    ) -> None:
        self.model = model
        self.output_tokens = output_tokens
        self.requests: list[LlmRequest] = []

    @override
    async def ask(self, request: LlmRequest) -> LlmReply:
        self.requests.append(request)
        last = len(listed_plays(request.message)) - 1
        return reply(
            answer_text(last),
            usage=TokenUsage(output_tokens=self.output_tokens),
            model=DEFAULT_MODEL if self.model is None else self.model,
        )


class LastPlayGpt(LlmClient):
    """Chooses the last play of every message, as the model that was asked.

    :param delay: Seconds each call takes before it answers.
    """

    def __init__(self, delay: float = 0.0) -> None:
        self.delay = delay
        self.requests: list[LlmRequest] = []

    @override
    async def ask(self, request: LlmRequest) -> LlmReply:
        self.requests.append(request)
        await asyncio.sleep(self.delay)
        last = len(listed_plays(request.message)) - 1
        return reply(answer_text(last, "Last but not least."), model=request.model)


class Rig:
    """The wired server over one in-memory database, with a fake client per provider."""

    def __init__(
        self,
        client: LlmClient | None,
        *,
        openai_client: LlmClient | None = None,
        database: InMemoryDatabase | None = None,
        settings: Settings | None = None,
        clock: ManualClock | None = None,
    ) -> None:
        self.database = InMemoryDatabase() if database is None else database
        self.clock = ManualClock(NOW) if clock is None else clock
        self.notices: list[FallbackNotice] = []
        self.app: Application = build_application(
            database=self.database,
            dice=SeededDiceSource(2026),
            clock=self.clock,
            ids=CountingIds(),
            ratings=Ratings(),
            settings=settings,
            claude_client=client,
            openai_client=openai_client,
            notices=self.notices.append,
        )

    async def start(self, bot: UserId, difficulty: str | None = None) -> MatchId:
        await start_application(self.app)
        guest = await self.app.create_guest.execute()
        self.guest = guest.principal
        started = await self.app.start_match.execute(
            guest.principal,
            NewMatch(
                settings=ONE_POINT,
                opponent=AgainstBot(bot_id=bot, difficulty=difficulty),  # type: ignore[arg-type]
            ),
        )
        return started.match_id

    async def play(self, match_id: MatchId, answer: object = None) -> Phase:
        session = await self.app.match_sessions.session(match_id)
        await play_client_seat(
            self.app.match_sessions,
            session,
            self.guest,
            ScriptedPerson().answer if answer is None else answer,  # type: ignore[arg-type]
        )
        return session.state.phase

    def switch_now(self, *, on: bool) -> None:
        """Set the switch as the operator's command does, and let it be read."""
        self.database.operator_settings._settings[LLM_KILL_SWITCH] = OperatorSetting(
            key=LLM_KILL_SWITCH, value="true" if on else "false", updated_at=NOW
        )
        self.clock.advance(SWITCH_REFRESH)

    async def stop(self) -> None:
        await shutdown_application(self.app)


async def said_in(
    rig: Rig, match_id: MatchId
) -> list[tuple[int, object, str, str, str]]:
    """What the bots said in a match: the event, the author, the side, the kind and
    the text of each line, in the order of the log."""
    async with rig.database.unit_of_work() as uow:
        log = await uow.matches.events(match_id)
    return [
        (line.seq, line.author, line.side.value, line.kind, line.text)
        for event in log
        for line in event.commentary
    ]
