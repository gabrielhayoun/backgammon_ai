"""Use case: handle a turn command, the one path every seat's action takes (ADR-005).

A browser, a built-in bot and later an MCP client all send their actions here, so they
meet the same checks and the same rules. Each command is one unit of work (ADR-004):

1. check that the principal may play, that the match exists and that the principal
   holds a seat in it;
2. answer a command id the match has already recorded with what it recorded, as a
   duplicate, without writing anything;
3. refuse a turn id that is not the match's current one (``STALE_TURN``);
4. work out the side the principal acts for, draw the dice the action needs, and let
   the engine decide;
5. append the events after the version they were decided on, with what the seat said
   (BG-66), save the new snapshot, commit, and only then publish.

A store that refuses the commit because another writer went first gets the same
command again, once: the rerun sees the new version, so it answers with the duplicate
or refuses the turn as stale. The engine's own refusals reach the caller unchanged,
after the rollback; dice drawn for a refused command are never stored or shown.
"""

import logging
from dataclasses import replace
from typing import Final

from backgammon_engine import (
    AcceptResignation,
    Command,
    DropDouble,
    Event,
    MatchDecider,
    MatchState,
    OfferDouble,
    OfferResignation,
    Phase,
    RejectResignation,
    Roll,
    Side,
    StartGame,
    SubmitPlay,
    TakeDouble,
)
from backgammon_server.application.access import (
    require_participant,
    require_player,
    side_for,
)
from backgammon_server.application.actions import (
    AnswerDouble,
    AnswerResignation,
    ChoosePlay,
    Double,
    Resign,
    RollDice,
    StartNextGame,
    TurnAction,
    TurnCommand,
    TurnOutcome,
)
from backgammon_server.application.commentary import remark_of
from backgammon_server.application.errors import (
    DuplicateCommandError,
    StaleTurnError,
    VersionConflictError,
)
from backgammon_server.application.identity import Principal
from backgammon_server.application.loading import load_match
from backgammon_server.application.logs import bind, event
from backgammon_server.application.metrics import NO_METRICS, Metrics
from backgammon_server.application.ports import (
    Clock,
    DiceSource,
    EventPublisher,
    UnitOfWorkFactory,
)

__all__ = ["MAX_OPENING_ROLLS", "HandleTurnCommand"]

_LOGGER: Final = logging.getLogger(__name__)

MAX_OPENING_ROLLS: Final = 100
"""How many tied opening rolls in a row stop a game's start: only a broken dice source
ties that often (the chance with fair dice is 6 to the power -100)."""


class HandleTurnCommand:
    """Carry out a seat's turn command, as one unit of work.

    :param unit_of_work: Opens the unit of work.
    :param publisher: Publishes the command's events after the commit.
    :param dice: Rolls the dice of ``RollDice`` and ``StartNextGame``.
    :param clock: Stamps the events and the snapshot.
    :param metrics: Counts each command carried out, or repeated (BG-74).
    """

    __slots__ = (
        "_clock",
        "_decider",
        "_dice",
        "_metrics",
        "_publisher",
        "_unit_of_work",
    )

    def __init__(
        self,
        *,
        unit_of_work: UnitOfWorkFactory,
        publisher: EventPublisher,
        dice: DiceSource,
        clock: Clock,
        metrics: Metrics = NO_METRICS,
    ) -> None:
        """Keep the ports."""
        self._unit_of_work = unit_of_work
        self._publisher = publisher
        self._dice = dice
        self._clock = clock
        self._metrics = metrics
        self._decider = MatchDecider()

    async def execute(self, principal: Principal, command: TurnCommand) -> TurnOutcome:
        """Carry out ``command`` for ``principal``.

        :param principal: Who sends it.
        :param command: The action, the match, the command id and the turn id.
        :return: What the command recorded, or recorded the first time if it is a
            duplicate, and where the match stands now.
        :raises RoleRequiredError: If the principal may not play.
        :raises MatchNotFoundError: If the match does not exist.
        :raises NotAParticipantError: If the principal holds no seat in the match.
        :raises StaleTurnError: If the turn id is not the match's current one.
        :raises IllegalCommandError: If the engine refuses the action (its subclasses:
            the wrong phase, the wrong side, an unavailable cube).
        :raises UnknownPlayError: If the play id names no legal play.
        """
        require_player(principal)
        with bind(match_id=str(command.match_id), command_id=str(command.cmd_id)):
            try:
                outcome = await self._attempt(principal, command)
            except (VersionConflictError, DuplicateCommandError):
                outcome = await self._attempt(principal, command)
            _log(principal, command, outcome)
            self._metrics.command_applied(
                type(command.action).__name__, repeated=outcome.duplicate
            )
        return outcome

    async def _attempt(self, principal: Principal, command: TurnCommand) -> TurnOutcome:
        """Run the command's unit of work once."""
        async with self._unit_of_work() as uow:
            loaded = await load_match(uow.matches, command.match_id)
            sides = require_participant(principal, loaded.record)
            original = await uow.matches.command_events(
                command.match_id, command.cmd_id
            )
            if original:
                return TurnOutcome(
                    match_id=command.match_id,
                    cmd_id=command.cmd_id,
                    events=original,
                    state=loaded.state,
                    version=loaded.version,
                    duplicate=True,
                )
            if command.turn_id != loaded.turn_id:
                raise StaleTurnError(current=loaded.turn_id, received=command.turn_id)
            side = side_for(sides, loaded.state, command.action)
            events = self._decide(loaded.state, side, command.action)
            state = self._decider.fold(events, loaded.state)
            now = self._clock.now()
            remark = remark_of(principal.user_id, side, command.comment)
            recorded = await uow.matches.append(
                command.match_id,
                events,
                expected_version=loaded.version,
                cmd_id=command.cmd_id,
                recorded_at=now,
                remarks=() if remark is None else (remark,),
            )
            version = recorded[-1].seq
            await uow.matches.update(
                replace(loaded.record, state=state, version=version, updated_at=now)
            )
            await uow.commit()
        await self._publisher.publish(command.match_id, recorded)
        return TurnOutcome(
            match_id=command.match_id,
            cmd_id=command.cmd_id,
            events=recorded,
            state=state,
            version=version,
            duplicate=False,
        )

    def _decide(
        self, state: MatchState, side: Side, action: TurnAction
    ) -> tuple[Event, ...]:
        """Return the events the engine records for ``action`` sent for ``side``."""
        if isinstance(action, StartNextGame):
            return self._start_next_game(state)
        return self._decider.decide(state, self._command(side, action))

    def _command(
        self,
        side: Side,
        action: RollDice
        | ChoosePlay
        | Double
        | AnswerDouble
        | Resign
        | AnswerResignation,
    ) -> Command:
        """Translate an action into the engine's command, rolling the dice it needs."""
        match action:
            case RollDice():
                return Roll(side=side, dice=self._dice.roll())
            case ChoosePlay(play_id=play_id):
                return SubmitPlay(side=side, play_id=play_id)
            case Double():
                return OfferDouble(side=side)
            case Resign(level=level):
                return OfferResignation(side=side, level=level)
            case _:
                return _answer(side, action)

    def _start_next_game(self, state: MatchState) -> tuple[Event, ...]:
        """Roll the opening until it is not a tie; return every event it records.

        :raises RuntimeError: If :data:`MAX_OPENING_ROLLS` rolls in a row tie.
        """
        events: list[Event] = []
        current = state
        for _ in range(MAX_OPENING_ROLLS):
            opening = StartGame(opening=self._dice.roll())
            caused = self._decider.decide(current, opening)
            events.extend(caused)
            current = self._decider.fold(caused, current)
            if current.phase is not Phase.GAME_OVER:
                return tuple(events)
        msg = (
            f"the dice source rolled {MAX_OPENING_ROLLS} tied opening rolls in a "
            "row: it is broken"
        )
        raise RuntimeError(msg)


def _log(principal: Principal, command: TurnCommand, outcome: TurnOutcome) -> None:
    """Say that the command was applied, or was a repeat of one the match recorded."""
    action = type(command.action).__name__
    if outcome.duplicate:
        _LOGGER.info(
            "match %s: command %s of %s was repeated; nothing changed",
            command.match_id,
            command.cmd_id,
            principal.user_id,
            extra=event("command.repeated", user_id=principal.user_id, action=action),
        )
        return
    _LOGGER.info(
        "match %s: %s of %s applied at version %d",
        command.match_id,
        action,
        principal.user_id,
        outcome.version,
        extra=event(
            "command.applied",
            user_id=principal.user_id,
            action=action,
            turn_id=int(command.turn_id),
        ),
    )


def _answer(side: Side, action: AnswerDouble | AnswerResignation) -> Command:
    """Translate the answer to a double or a resignation into the engine's command."""
    if isinstance(action, AnswerDouble):
        return TakeDouble(side=side) if action.take else DropDouble(side=side)
    if action.accept:
        return AcceptResignation(side=side)
    return RejectResignation(side=side)
