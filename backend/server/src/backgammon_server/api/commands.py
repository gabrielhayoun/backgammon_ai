"""The socket's mappings: frames to turn commands, and answers back (BG-24).

A participant's game commands arrive as the protocol's messages, and each becomes the
application's :class:`~backgammon_server.application.TurnCommand`, one to one
(:func:`turn_command`):

==================  ====================================================
Message             Turn action
==================  ====================================================
``roll``            ``RollDice``: the server draws the dice
``submit_play``     ``ChoosePlay``, with the leaf's play id
``offer_double``    ``Double``
``respond_double``  ``AnswerDouble``: ``take`` takes, ``drop`` drops
``offer_resign``    ``Resign``, at the level offered
``respond_resign``  ``AnswerResignation``: ``accept`` or not
``ready``           ``StartNextGame``: the server rolls the opening
==================  ====================================================

The command id keeps its canonical text, so the match's log records the id the client
chose, and the turn id is the decision's.

Every command gets one answer carrying its ``cmd_id`` (ADR-005): an ``ack``
(:func:`ack_message`), marked as a duplicate when the match had recorded the command
already, or an ``error`` (:func:`error_message`), whose code and message are the REST
API's for the same error (:func:`~backgammon_server.api.errors.refusal_for`), so that a
client reads both the same way. Frames the parser refuses, commands sent before
``hello`` and a ``hello`` in another protocol version have answers of their own.

A watcher of an exhibition (BG-67) sends no command that is ever applied: its ``hello``
is answered with a ``welcome`` (:func:`welcome_message`), and any command with
``FORBIDDEN`` (:func:`watcher_command_message`).

The Bot API (BG-50) takes the same game commands (the protocol's
:data:`~backgammon_protocol.messages.CommandMessage`) and maps them the same way; its
answers carry the match too (:func:`bot_ack_message`, :func:`bot_error_message`).
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

import backgammon_engine as engine
from backgammon_protocol import (
    PROTOCOL_VERSION,
    WIN_LEVELS,
    AckMessage,
    BotAckMessage,
    BotErrorMessage,
    CommandId,
    CommandMessage,
    ErrorMessage,
    InvalidMessageError,
    OfferDoubleMessage,
    ReadyMessage,
    RespondDoubleMessage,
    RespondResignMessage,
    RollMessage,
    SubmitPlayMessage,
    WelcomeMessage,
    WinLevel,
)
from backgammon_server.api.errors import Refusal, refusal_for
from backgammon_server.api.views import user_view
from backgammon_server.application import (
    AnswerDouble,
    AnswerResignation,
    ChoosePlay,
    CmdId,
    Double,
    MatchId,
    NotAParticipantError,
    Participation,
    Resign,
    RollDice,
    StartNextGame,
    TurnAction,
    TurnCommand,
    TurnId,
    TurnOutcome,
)

__all__ = [
    "ack_message",
    "bot_ack_message",
    "bot_error_message",
    "bot_hello_first_message",
    "error_message",
    "hello_first_message",
    "invalid_frame_message",
    "turn_command",
    "unsupported_version_message",
    "watcher_command_message",
    "welcome_message",
]

_ENGINE_LEVELS: Final[Mapping[WinLevel, engine.WinLevel]] = MappingProxyType(
    {wire: level for level, wire in WIN_LEVELS.items()}
)
"""The engine's level of each level the wire names: the protocol's table, inverted."""


def turn_command(match_id: MatchId, message: CommandMessage) -> TurnCommand:
    """Return the turn command a game command stands for.

    :param match_id: The match of the socket the command came through.
    :param message: The command, as the client sent it.
    :return: The command, with the client's command id in canonical text and the turn
        id of the decision it answers.
    """
    return TurnCommand(
        match_id=match_id,
        cmd_id=CmdId(str(message.cmd_id)),
        turn_id=TurnId(message.turn_id),
        action=_action(message),
    )


def ack_message(cmd_id: CommandId, outcome: TurnOutcome) -> AckMessage:
    """Return the ``ack`` of a command the match has applied, now or before.

    :param cmd_id: The command's id, as the client sent it.
    :param outcome: What the command recorded; a duplicate changed nothing.
    """
    return AckMessage(type="ack", cmd_id=cmd_id, duplicate=outcome.duplicate)


def error_message(cmd_id: CommandId | None, refusal: Refusal) -> ErrorMessage:
    """Return the ``error`` that refuses a command, as REST would refuse it.

    :param cmd_id: The command's id; ``None`` when the frame had no readable one.
    :param refusal: How the API refuses the error the command raised: its code and
        message; the HTTP status means nothing on a socket.
    """
    return ErrorMessage(
        type="error",
        cmd_id=cmd_id,
        code=refusal.error.code,
        message=refusal.error.message,
    )


def invalid_frame_message(error: InvalidMessageError) -> ErrorMessage:
    """Return the ``error`` that refuses a frame the protocol cannot read.

    :param error: What the parser found wrong; it carries the frame's command id when
        the frame has a valid one.
    """
    return ErrorMessage(
        type="error", cmd_id=error.cmd_id, code="INVALID_MESSAGE", message=str(error)
    )


WATCHER_CANNOT_ACT: Final = (
    "a watcher only follows the match: it holds no seat, and no command it sends is "
    "ever applied"
)
"""What a watcher is told when it sends a command."""


def welcome_message(place: Participation) -> WelcomeMessage:
    """Return the ``welcome`` a watcher gets after its ``hello``.

    :param place: The watcher's place in the exhibition: its two players. Every watcher
        sees the board from White's side.
    """
    return WelcomeMessage(
        type="welcome",
        role="watcher",
        perspective="white",
        white=user_view(place.white),
        black=user_view(place.black),
    )


def watcher_command_message(cmd_id: CommandId) -> ErrorMessage:
    """Return the ``error`` that refuses a command a watcher sent: ``FORBIDDEN``.

    :param cmd_id: The command's id.
    """
    return error_message(cmd_id, refusal_for(NotAParticipantError(WATCHER_CANNOT_ACT)))


def hello_first_message(cmd_id: CommandId) -> ErrorMessage:
    """Return the ``error`` that refuses a command sent before ``hello``.

    :param cmd_id: The command's id.
    """
    return ErrorMessage(
        type="error",
        cmd_id=cmd_id,
        code="INVALID_MESSAGE",
        message=(
            "this connection has not said hello: send hello with the last seq you "
            "applied, then the command"
        ),
    )


def unsupported_version_message(version: int) -> ErrorMessage:
    """Return the ``error`` that refuses a ``hello`` in another protocol version.

    :param version: The version the client speaks.
    """
    return ErrorMessage(
        type="error",
        cmd_id=None,
        code="UNSUPPORTED_PROTOCOL_VERSION",
        message=(
            f"this server speaks protocol version {PROTOCOL_VERSION}, not {version}: "
            "load the current version of the app"
        ),
    )


def bot_ack_message(
    match_id: MatchId, cmd_id: CommandId, outcome: TurnOutcome
) -> BotAckMessage:
    """Return the Bot API's ``ack`` of a command the match has applied, now or before.

    The bot socket sends it, and ``POST /api/v1/bot/matches/{match_id}/commands``
    answers it (BG-50).

    :param match_id: The command's match.
    :param cmd_id: The command's id, as the bot sent it.
    :param outcome: What the command recorded; a duplicate changed nothing.
    """
    return BotAckMessage(
        type="ack", match_id=match_id, cmd_id=cmd_id, duplicate=outcome.duplicate
    )


def bot_error_message(
    error: ErrorMessage, *, match_id: str | None, retry_after: int | None = None
) -> BotErrorMessage:
    """Return the bot socket's ``error`` for what the match socket would answer.

    The code and the message are the browser's, so that every client reads them the
    same way; the bot's adds the match, and how long to wait after ``LIMIT_REACHED``.

    :param error: The match socket's answer to the same frame.
    :param match_id: The frame's match, when it named a valid one.
    :param retry_after: For ``LIMIT_REACHED``, the seconds to wait.
    """
    return BotErrorMessage(
        type="error",
        match_id=match_id,
        cmd_id=error.cmd_id,
        code=error.code,
        message=error.message,
        retry_after=retry_after,
    )


def bot_hello_first_message(match_id: str, cmd_id: CommandId) -> BotErrorMessage:
    """Return the bot socket's ``error`` that refuses a command sent before ``hello``.

    :param match_id: The command's match.
    :param cmd_id: The command's id.
    """
    return BotErrorMessage(
        type="error",
        match_id=match_id,
        cmd_id=cmd_id,
        code="INVALID_MESSAGE",
        message="this connection has not said hello: send hello, then the command",
        retry_after=None,
    )


def _action(message: CommandMessage) -> TurnAction:
    """Return the turn action a game command asks for.

    The last case is the one message left, ``offer_resign``: mypy narrows the
    wildcard to it, so a message added to
    :data:`~backgammon_protocol.messages.CommandMessage` without a case of its own
    fails the type check.
    """
    action: TurnAction
    match message:
        case RollMessage():
            action = RollDice()
        case SubmitPlayMessage(play_id=play_id):
            action = ChoosePlay(play_id=engine.PlayId(play_id))
        case OfferDoubleMessage():
            action = Double()
        case RespondDoubleMessage(response=response):
            action = AnswerDouble(take=response == "take")
        case RespondResignMessage(accept=accept):
            action = AnswerResignation(accept=accept)
        case ReadyMessage():
            action = StartNextGame()
        case _:
            action = Resign(level=_ENGINE_LEVELS[message.level])
    return action
