"""What each tool does: the bot's seat as a language model uses it (BG-61).

A :class:`Player` is the logic behind the tools, over the Bot API's port. It keeps the
rules that the API asks of a client, and the ones a model needs, and none of the
game's: it never works out what is legal, since the server is the authority (ADR-003)
and a model chooses among the plays the server listed.

- **One call, one command.** Each action sends one Bot API command with a new UUIDv7
  ``cmd_id`` and the ``turn_id`` of the decision the model was shown. The Player keeps
  that one decision for each match, the last it showed, so that a model answers what it
  saw: if the match moved on, the server refuses the command as stale and nothing is
  applied. It keeps no other match state.
- **An unanswered command is sent again, with the same id.** A command that got no
  answer (a timeout, a dropped connection, a server that is stopping) is sent again, as
  the same object, a few times: the server applies it once and answers a repeat as a
  duplicate. If no answer ever comes the model is told that the command may or may not
  have been applied, and to read the match before acting again; its next command can
  never be applied twice, because the decision it answers has a number.
- **A limit is told, not waited out.** A 429 becomes a refusal that names the wait the
  server asked for: a model decides what to do with the time, and a tool call stays
  short.
- **One waiting poll at a time.** The server lets a token have one waiting poll, so
  :meth:`Player.wait_for_turn` takes a lock for the whole of its wait.
- **A refusal says why, and what is allowed.** An action the decision does not list is
  refused before it is sent, and a refusal by the server is explained; both say what the
  model owes and which tools answer it. Nothing a refused call does reaches the match.

The tools' texts and views are :mod:`~backgammon_mcp.render` and
:mod:`~backgammon_mcp.describe`; this module decides, and they write.
"""

import asyncio
import math
import time
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Final, Literal
from uuid import UUID

from pydantic import ValidationError

from backgammon_bot import (
    BotSdkError,
    CommandRefusedError,
    ConnectionLostError,
    TokenRejectedError,
    TooManyCallsError,
    uuid7,
)
from backgammon_mcp.describe import (
    legal_plays_of,
    match_list_of,
    state_of,
    why_no_double,
)
from backgammon_mcp.errors import ToolRefusal
from backgammon_mcp.notation import find_plays, write_play
from backgammon_mcp.ports import BotGateway
from backgammon_mcp.render import owed_sentence, plays_text, state_text
from backgammon_mcp.views import (
    ActionResult,
    LegalPlays,
    MatchList,
    MatchStarted,
    MatchState,
    TurnWait,
)
from backgammon_protocol import (
    BotAckMessage,
    BotDecision,
    BotMatchDetail,
    BotMatchRequest,
    CommandMessage,
    CommandType,
    MatchFormat,
    MatchToPoints,
    MoneySession,
    OfferDoubleMessage,
    OfferResignMessage,
    PlayView,
    ReadyMessage,
    RespondDoubleMessage,
    RespondResignMessage,
    RollMessage,
    SubmitPlayMessage,
    WinLevel,
)

__all__ = [
    "MAX_WAIT",
    "OTHER_MATCH_PAUSE",
    "POLL_SLICE",
    "RESEND_ATTEMPTS",
    "RESEND_PAUSE",
    "Player",
    "Shown",
    "Sleep",
]

type Sleep = Callable[[float], Awaitable[None]]
"""Waits for some seconds: ``asyncio.sleep`` by default, replaced by tests."""

MAX_WAIT: Final = 30
"""The longest a ``wait_for_turn`` may wait, in seconds: the Bot API's longest poll."""

POLL_SLICE: Final = 3
"""The longest one poll of a wait lasts, in seconds, so that the end of a match is seen.

A poll wakes when the bot owes a decision, in any match, and nothing wakes it when a
match ends on the opponent's move: the wait reads the match again after each slice."""

RESEND_ATTEMPTS: Final = 3
"""How many times a command that gets no answer is sent, the first time included."""

RESEND_PAUSE: Final = 1.0
"""Seconds before the first resend; each further resend waits that much longer."""

OTHER_MATCH_PAUSE: Final = 1.0
"""Seconds to rest when a poll answered at once with another match's decisions."""

_WAIT_AGAIN: Final = "Call wait_for_turn to see what comes next."
_BAD_REQUEST: Final = (
    "Nothing was started. The opponent is a built-in bot's id (letters, digits, - and "
    "_), and a match is played to 1 to 64 points."
)
_UNANSWERED: Final = (
    "The server did not answer, even after sending the command again. It may or may "
    "not have been applied: call get_match_state to see where the match stands before "
    "you act again."
)


@dataclass(frozen=True, slots=True)
class Shown:
    """What a model was last shown of a match it owes a decision in.

    :param decision: The decision, whose ``turn_id`` and plays the model answers.
    :param state: The match as it was described to the model then.
    """

    decision: BotDecision
    state: MatchState


class Player:
    """The tools' logic over the Bot API's port.

    :param gateway: The Bot API's client, or a fake of it.
    :param sleep: Waits; ``asyncio.sleep``, but for tests.
    :param now: A monotonic clock in seconds; ``time.monotonic``, but for tests.
    :param new_command_id: Makes the UUIDv7 each command carries.
    """

    def __init__(
        self,
        gateway: BotGateway,
        *,
        sleep: Sleep = asyncio.sleep,
        now: Callable[[], float] = time.monotonic,
        new_command_id: Callable[[], UUID] = uuid7,
    ) -> None:
        """Keep the port, and wait for nothing: a Player reads no match until asked."""
        self._gateway = gateway
        self._sleep = sleep
        self._now = now
        self._new_command_id = new_command_id
        self._shown: dict[str, Shown] = {}
        self._polling = asyncio.Lock()

    # ----------------------------------------------------------------------- reading

    async def get_match_state(self, match_id: str) -> MatchState:
        """Describe a match as it stands, and what the bot owes in it."""
        return state_of(await self._read(match_id))

    async def list_legal_plays(self, match_id: str) -> LegalPlays:
        """List the legal plays of the roll the bot owes a play for.

        :raises ToolRefusal: If the bot owes no play in the match, saying what it owes.
        """
        detail = await self._read(match_id)
        decision = detail.decision
        if decision is None or decision.kind != "play":
            msg = (
                f"There are no plays to choose from. {owed_sentence(state_of(detail))}"
            )
            raise ToolRefusal(msg)
        return legal_plays_of(decision)

    async def wait_for_turn(self, match_id: str, timeout_seconds: int) -> TurnWait:
        """Wait until the bot owes a decision in the match, or the match is over.

        There is no wait for one match in the Bot API, so this reads the match, then
        long-polls the token's decisions in short slices, and reads the match again
        after each: a poll wakes for a decision in any match, and nothing wakes it when
        this match ends. It never blocks longer than asked.

        :param match_id: The match to wait in.
        :param timeout_seconds: The longest to wait, from 0 to 30; 0 reads and returns.
        """
        deadline = self._now() + min(max(timeout_seconds, 0), MAX_WAIT)
        async with self._polling:
            while True:
                detail = await self._read(match_id)
                if detail.status == "finished":
                    return TurnWait(
                        outcome="match_over", state=state_of(detail), legal_plays=None
                    )
                decision = detail.decision
                if decision is not None:
                    plays = (
                        legal_plays_of(decision) if decision.kind == "play" else None
                    )
                    return TurnWait(
                        outcome="your_turn", state=state_of(detail), legal_plays=plays
                    )
                remaining = deadline - self._now()
                if remaining < 1:  # a poll waits whole seconds, and at least one
                    return TurnWait(
                        outcome="keep_waiting", state=state_of(detail), legal_plays=None
                    )
                with _translated():
                    decisions = await self._gateway.poll(
                        min(int(remaining), POLL_SLICE)
                    )
                if decisions and all(item.match_id != match_id for item in decisions):
                    # The poll answered at once for another match: it would again.
                    rest = min(OTHER_MATCH_PAUSE, deadline - self._now())
                    await self._sleep(max(rest, 0.0))

    async def list_matches(self, limit: int, cursor: str | None) -> MatchList:
        """List the bot's matches, newest first, a page at a time."""
        with _translated():
            page = await self._gateway.list_matches(limit=limit, cursor=cursor)
        return match_list_of(page)

    # -------------------------------------------------------------------- starting

    async def start_match(
        self,
        opponent: str,
        scoring: Literal["match", "money"],
        points: int,
        *,
        jacoby: bool,
    ) -> MatchStarted:
        """Start a match against a built-in bot, and show the model how it stands.

        The match is read once it exists, so that the model has been shown it and may
        act at once; who owes the first decision depends on the opening roll.

        :param opponent: The built-in bot's user id, such as ``bot-random``.
        :param scoring: ``match`` to play to ``points``, or ``money`` for a session.
        :param points: The points a match is played to, from 1 to 64.
        :param jacoby: Whether a money session is played with the Jacoby rule.
        :raises ToolRefusal: If the request is not valid, the opponent is not a built-in
            bot (the refusal names the ones that are), or the bot plays as many matches
            as it may.
        """
        request = _request(opponent, scoring, points, jacoby=jacoby)
        try:
            snapshot = await self._gateway.start_match(request)
        except BotSdkError as error:
            raise _start_refusal(error) from error
        try:
            detail = await self._read(snapshot.match_id)
        except ToolRefusal as refusal:
            msg = (
                f"The match {snapshot.match_id} was started, but it could not be read: "
                f"{refusal} Call get_match_state with that match id."
            )
            raise ToolRefusal(msg) from refusal
        return MatchStarted(match_id=snapshot.match_id, state=state_of(detail))

    # ---------------------------------------------------------------------- acting

    async def roll_dice(self, match_id: str) -> ActionResult:
        """Roll the dice, when the bot owes a turn."""
        shown = await self._answerable(match_id, "roll", "roll_dice")
        command = RollMessage(
            type="roll", cmd_id=self._new_command_id(), turn_id=shown.decision.turn_id
        )
        ack = await self._send(match_id, shown, command)
        return _done(
            match_id,
            "roll_dice",
            ack,
            "You rolled the dice.",
            "Call list_legal_plays to see the roll and your legal plays. If the roll "
            "allows no move the turn passes by itself: call wait_for_turn.",
        )

    async def make_play(self, match_id: str, play: int | str) -> ActionResult:
        """Make one of the legal plays, by its id or its notation.

        :param play: The play's id, such as ``3``, or its notation, such as
            ``24/18 13/11``.
        :raises ToolRefusal: If no legal play is that one, listing the legal plays.
        """
        shown = await self._answerable(match_id, "submit_play", "make_play")
        chosen = _choose(shown, play)
        command = SubmitPlayMessage(
            type="submit_play",
            cmd_id=self._new_command_id(),
            turn_id=shown.decision.turn_id,
            play_id=chosen.id,
        )
        ack = await self._send(match_id, shown, command)
        return _done(
            match_id,
            "make_play",
            ack,
            f"You played {chosen.id}: {write_play(chosen)}.",
            _WAIT_AGAIN,
        )

    async def offer_double(self, match_id: str) -> ActionResult:
        """Offer the opponent a double, when the bot owes a turn and may double."""
        shown = await self._answerable(match_id, "offer_double", "offer_double")
        command = OfferDoubleMessage(
            type="offer_double",
            cmd_id=self._new_command_id(),
            turn_id=shown.decision.turn_id,
        )
        ack = await self._send(match_id, shown, command)
        return _done(
            match_id,
            "offer_double",
            ack,
            "You offered a double. The opponent takes it, or drops and loses the game.",
            _WAIT_AGAIN,
        )

    async def respond_to_double(
        self, match_id: str, response: Literal["take", "drop"]
    ) -> ActionResult:
        """Take or drop the opponent's double."""
        shown = await self._answerable(match_id, "respond_double", "respond_to_double")
        command = RespondDoubleMessage(
            type="respond_double",
            cmd_id=self._new_command_id(),
            turn_id=shown.decision.turn_id,
            response=response,
        )
        ack = await self._send(match_id, shown, command)
        words = (
            "You took the double: the game goes on at the higher stake."
            if response == "take"
            else "You dropped the double: you give up the game."
        )
        return _done(match_id, "respond_to_double", ack, words, _WAIT_AGAIN)

    async def offer_resignation(self, match_id: str, level: WinLevel) -> ActionResult:
        """Offer to resign the game at a level: single, gammon or backgammon."""
        shown = await self._answerable(match_id, "offer_resign", "offer_resignation")
        command = OfferResignMessage(
            type="offer_resign",
            cmd_id=self._new_command_id(),
            turn_id=shown.decision.turn_id,
            level=level,
        )
        ack = await self._send(match_id, shown, command)
        return _done(
            match_id,
            "offer_resignation",
            ack,
            f"You offered to resign a {level} game. The opponent accepts or refuses.",
            _WAIT_AGAIN,
        )

    async def respond_to_resignation(self, match_id: str, accept: bool) -> ActionResult:
        """Accept or refuse the opponent's offer to resign."""
        shown = await self._answerable(
            match_id, "respond_resign", "respond_to_resignation"
        )
        command = RespondResignMessage(
            type="respond_resign",
            cmd_id=self._new_command_id(),
            turn_id=shown.decision.turn_id,
            accept=accept,
        )
        ack = await self._send(match_id, shown, command)
        words = (
            "You accepted the resignation: the game ends."
            if accept
            else "You refused the resignation: the game goes on."
        )
        return _done(match_id, "respond_to_resignation", ack, words, _WAIT_AGAIN)

    async def ready_for_next_game(self, match_id: str) -> ActionResult:
        """Say the bot is ready to start the next game."""
        shown = await self._answerable(match_id, "ready", "ready_for_next_game")
        command = ReadyMessage(
            type="ready", cmd_id=self._new_command_id(), turn_id=shown.decision.turn_id
        )
        ack = await self._send(match_id, shown, command)
        return _done(
            match_id,
            "ready_for_next_game",
            ack,
            "You said you are ready for the next game.",
            _WAIT_AGAIN,
        )

    # --------------------------------------------------------------------- plumbing

    async def _read(self, match_id: str) -> BotMatchDetail:
        """Read a match, and remember the decision the bot owes in it."""
        with _translated():
            detail = await self._gateway.match_detail(match_id)
        if detail.decision is None:
            self._shown.pop(match_id, None)
        else:
            self._shown[match_id] = Shown(detail.decision, state_of(detail))
        return detail

    async def _answerable(
        self, match_id: str, command: CommandType, tool: str
    ) -> Shown:
        """Return the decision the model was shown, if ``tool`` may answer it.

        A model that has not looked at the match yet is shown it now, and told to call
        again: it must answer a decision it has seen, whose plays and numbers it knows.

        :raises ToolRefusal: If the model was shown nothing, or the decision does not
            list the command; nothing is sent.
        """
        shown = self._shown.get(match_id)
        if shown is None:
            detail = await self._read(match_id)
            state = state_of(detail)
            if detail.decision is None:
                msg = f"Nothing was sent. {owed_sentence(state)}"
            else:
                msg = (
                    f"Nothing was sent: you had not looked at this match yet. It "
                    f"stands as follows; if {tool} is still what you want, call it "
                    f"again.\n{state_text(state)}"
                )
            raise ToolRefusal(msg)
        if command not in shown.decision.actions:
            why = (
                f" ({why_no_double(shown.decision)})"
                if command == "offer_double"
                else ""
            )
            msg = (
                f"Nothing was sent: {tool} is not an action you may take now{why}. "
                f"{owed_sentence(shown.state)}"
            )
            raise ToolRefusal(msg)
        return shown

    async def _send(
        self, match_id: str, shown: Shown, command: CommandMessage
    ) -> BotAckMessage:
        """Send a command, again if it gets no answer; the model is shown the failures.

        The same command object goes each time, so the server applies it once.
        """
        for attempt in range(1, RESEND_ATTEMPTS + 1):
            try:
                ack = await self._gateway.send(match_id, command)
            except ConnectionLostError:
                if attempt < RESEND_ATTEMPTS:
                    await self._sleep(attempt * RESEND_PAUSE)
            except CommandRefusedError as refused:
                if refused.code == "STALE_TURN":
                    self._shown.pop(match_id, None)
                raise _refusal_for(refused, shown) from refused
            except BotSdkError as error:
                raise _refusal_for(error, shown) from error
            else:
                self._shown.pop(match_id, None)
                return ack
        raise ToolRefusal(_UNANSWERED)


def _done(
    match_id: str, action: str, ack: BotAckMessage, summary: str, next_step: str
) -> ActionResult:
    """Describe an action the server applied, or had applied already."""
    return ActionResult(
        match_id=match_id,
        action=action,
        duplicate=ack.duplicate,
        summary=summary,
        next_step=next_step,
    )


def _choose(shown: Shown, play: int | str) -> PlayView:
    """Find the legal play a model named by id or notation.

    :raises ToolRefusal: If it names none, listing the legal plays.
    """
    plays = shown.decision.plays or ()
    if isinstance(play, str) and play.strip().isdecimal():
        play = int(play)
    if isinstance(play, int):
        found = tuple(candidate for candidate in plays if candidate.id == play)
        named = f"There is no legal play with the id {play}."
    else:
        found = find_plays(play, plays)
        named = f"No legal play is written {play!r}."
    if not found:
        raise ToolRefusal(
            f"Nothing was sent. {named}\n{plays_text(legal_plays_of(shown.decision))}"
        )
    return found[0]


def _request(
    opponent: str, scoring: Literal["match", "money"], points: int, *, jacoby: bool
) -> BotMatchRequest:
    """Write the request to start a match.

    :raises ToolRefusal: If the platform's models do not accept it.
    """
    try:
        match_format: MatchFormat = (
            MatchToPoints(type="match", length=points)
            if scoring == "match"
            else MoneySession(type="money", jacoby=jacoby)
        )
        return BotMatchRequest(opponent=opponent, format=match_format)
    except ValidationError:
        raise ToolRefusal(_BAD_REQUEST) from None


@contextmanager
def _translated() -> Iterator[None]:
    """Turn the SDK's errors into the refusals a model reads."""
    try:
        yield
    except BotSdkError as error:
        raise _refusal_for(error, None) from error


def _refusal_for(error: BotSdkError, shown: Shown | None) -> ToolRefusal:
    """Write an SDK error as a refusal: what happened, and what the model may do."""
    if isinstance(error, TooManyCallsError):
        wait = (
            "a little while"
            if error.retry_after is None
            else f"{math.ceil(error.retry_after)} seconds"
        )
        return ToolRefusal(
            f"The platform says this bot has made too many calls. Wait {wait}, then "
            "try again."
        )
    if isinstance(error, TokenRejectedError):
        return ToolRefusal(
            "The platform no longer accepts this bot's token: it may have been "
            "revoked. Tell the person who runs this server to ask the operator for a "
            "new one."
        )
    if isinstance(error, ConnectionLostError):
        return ToolRefusal("The platform did not answer. Try again in a moment.")
    if isinstance(error, CommandRefusedError):
        return _refusal_by_code(error, shown)
    return ToolRefusal(
        f"The platform's answer could not be used ({type(error).__name__}). This "
        "server and the platform may be different versions: tell the person who runs "
        "this server."
    )


def _start_refusal(error: BotSdkError) -> ToolRefusal:
    """Write why a match was not started: the platform's words, and what to do."""
    if isinstance(error, CommandRefusedError):
        advice = (
            " Call list_matches to see them." if error.code == "LIMIT_REACHED" else ""
        )
        return ToolRefusal(f"Nothing was started: {error.message}.{advice}")
    return _refusal_for(error, None)


def _refusal_by_code(error: CommandRefusedError, shown: Shown | None) -> ToolRefusal:
    """Explain a refusal of the platform by its code."""
    match error.code:
        case "STALE_TURN":
            return ToolRefusal(
                "Not applied: the match moved on since you last looked, so the "
                "decision you answered has passed. Call get_match_state to see where "
                "it stands."
            )
        case "NOT_FOUND" | "FORBIDDEN":
            return ToolRefusal(
                "This bot has no match with that id. Call list_matches to see its "
                "matches."
            )
        case "UNKNOWN_PLAY":
            return ToolRefusal(
                "Not applied: the platform knows no legal play with that id. Call "
                "list_legal_plays for the plays."
            )
        case _:
            owed = "" if shown is None else f" {owed_sentence(shown.state)}"
            return ToolRefusal(
                f"Not applied: the platform refused it ({error}). Call "
                f"get_match_state to see what you may do.{owed}"
            )
