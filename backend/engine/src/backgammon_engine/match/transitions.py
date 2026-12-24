"""The transition table of a match: what each phase accepts, and what follows.

ADR-004 holds the legal transitions of a match as data, in one place. Each row of
:data:`TRANSITIONS` is a phase, a command it accepts, the events that command causes
and the phase that follows; when one command can end in different phases, each
outcome is its own row, and its ``case`` says when it applies. The table has three
readers:

- the decider refuses every command that :func:`accepted_commands` does not list for
  the match's phase;
- the tests check that every decision of the decider is one of the rows;
- :func:`state_diagram` draws it for the documentation, so the diagram cannot drift
  from the rules.

``None`` stands for a match that does not exist yet: it accepts ``create_match``
only. ``MATCH_OVER`` accepts nothing.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from backgammon_engine.match.commands import (
    AcceptResignation,
    Command,
    CreateMatch,
    DropDouble,
    Forfeit,
    OfferDouble,
    OfferResignation,
    RejectResignation,
    Roll,
    StartGame,
    SubmitPlay,
    TakeDouble,
)
from backgammon_engine.match.events import (
    CubeDropped,
    CubeOffered,
    CubeTaken,
    DiceRolled,
    Event,
    GameStarted,
    GameWon,
    MatchCreated,
    MatchForfeited,
    MatchWon,
    OpeningRolled,
    PlayMade,
    ResignAccepted,
    ResignOffered,
    ResignRejected,
    TurnPassed,
)
from backgammon_engine.state import Phase

__all__ = [
    "TRANSITIONS",
    "Transition",
    "accepted_commands",
    "command_name",
    "state_diagram",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class Transition:
    """One row of the transition table: a command a phase accepts, and its outcome.

    :param phase: The phase the match is in, or ``None`` before it exists.
    :param command: The kind of command the phase accepts.
    :param events: The kinds of events the command causes, in order.
    :param next_phase: The phase the events lead to.
    :param case: When this row applies, if the command has several outcomes in this
        phase; empty otherwise.

    >>> first = TRANSITIONS[0]
    >>> first.phase, command_name(first.command), first.next_phase
    (None, 'create_match', <Phase.GAME_OVER: 'game_over'>)
    """

    phase: Phase | None
    command: type[Command]
    events: tuple[type[Event], ...]
    next_phase: Phase
    case: str = ""


_START: Final = Phase.GAME_OVER
_TURN: Final = Phase.TURN_START
_PLAY: Final = Phase.AWAITING_PLAY
_CUBE: Final = Phase.CUBE_OFFERED
_RESIGN: Final = Phase.RESIGN_OFFERED
_OVER: Final = Phase.MATCH_OVER

TRANSITIONS: Final[tuple[Transition, ...]] = (
    Transition(
        phase=None, command=CreateMatch, events=(MatchCreated,), next_phase=_START
    ),
    Transition(
        phase=_START,
        command=StartGame,
        events=(OpeningRolled,),
        next_phase=_START,
        case="a tie",
    ),
    Transition(
        phase=_START,
        command=StartGame,
        events=(GameStarted, OpeningRolled),
        next_phase=_PLAY,
    ),
    Transition(
        phase=_START,
        command=StartGame,
        events=(GameStarted, OpeningRolled, TurnPassed),
        next_phase=_TURN,
        case="no legal play",
    ),
    Transition(
        phase=_START, command=Forfeit, events=(MatchForfeited,), next_phase=_OVER
    ),
    Transition(phase=_TURN, command=Roll, events=(DiceRolled,), next_phase=_PLAY),
    Transition(
        phase=_TURN,
        command=Roll,
        events=(DiceRolled, TurnPassed),
        next_phase=_TURN,
        case="no legal play",
    ),
    Transition(
        phase=_TURN, command=OfferDouble, events=(CubeOffered,), next_phase=_CUBE
    ),
    Transition(
        phase=_TURN,
        command=OfferResignation,
        events=(ResignOffered,),
        next_phase=_RESIGN,
    ),
    Transition(
        phase=_TURN, command=Forfeit, events=(MatchForfeited,), next_phase=_OVER
    ),
    Transition(phase=_PLAY, command=SubmitPlay, events=(PlayMade,), next_phase=_TURN),
    Transition(
        phase=_PLAY,
        command=SubmitPlay,
        events=(PlayMade, GameWon),
        next_phase=_START,
        case="last checker off",
    ),
    Transition(
        phase=_PLAY,
        command=SubmitPlay,
        events=(PlayMade, GameWon, MatchWon),
        next_phase=_OVER,
        case="match won",
    ),
    Transition(
        phase=_PLAY,
        command=OfferResignation,
        events=(ResignOffered,),
        next_phase=_RESIGN,
    ),
    Transition(
        phase=_PLAY, command=Forfeit, events=(MatchForfeited,), next_phase=_OVER
    ),
    Transition(phase=_CUBE, command=TakeDouble, events=(CubeTaken,), next_phase=_TURN),
    Transition(
        phase=_CUBE,
        command=DropDouble,
        events=(CubeDropped, GameWon),
        next_phase=_START,
    ),
    Transition(
        phase=_CUBE,
        command=DropDouble,
        events=(CubeDropped, GameWon, MatchWon),
        next_phase=_OVER,
        case="match won",
    ),
    Transition(
        phase=_CUBE, command=Forfeit, events=(MatchForfeited,), next_phase=_OVER
    ),
    Transition(
        phase=_RESIGN,
        command=AcceptResignation,
        events=(ResignAccepted, GameWon),
        next_phase=_START,
    ),
    Transition(
        phase=_RESIGN,
        command=AcceptResignation,
        events=(ResignAccepted, GameWon, MatchWon),
        next_phase=_OVER,
        case="match won",
    ),
    Transition(
        phase=_RESIGN,
        command=RejectResignation,
        events=(ResignRejected,),
        next_phase=_TURN,
        case="offered before rolling",
    ),
    Transition(
        phase=_RESIGN,
        command=RejectResignation,
        events=(ResignRejected,),
        next_phase=_PLAY,
        case="offered after rolling",
    ),
    Transition(
        phase=_RESIGN, command=Forfeit, events=(MatchForfeited,), next_phase=_OVER
    ),
)
"""Every legal transition of a match, phase by phase (spec BG-12, L001)."""

_ACCEPTED: Final[Mapping[Phase | None, frozenset[type[Command]]]] = MappingProxyType(
    {
        phase: frozenset(row.command for row in TRANSITIONS if row.phase is phase)
        for phase in (None, *Phase)
    }
)


def accepted_commands(phase: Phase | None) -> frozenset[type[Command]]:
    """Return the kinds of command that ``phase`` accepts.

    :param phase: A phase, or ``None`` for a match that does not exist yet.
    :return: The command classes of the table's rows for that phase.

    >>> sorted(command_name(kind) for kind in accepted_commands(Phase.CUBE_OFFERED))
    ['drop_double', 'forfeit', 'take_double']
    """
    return _ACCEPTED[phase]


def command_name(command: type[Command]) -> str:
    """Return a command's name in snake case, as the table and its diagram write it.

    :param command: A command class.
    :return: Its name, such as ``offer_double`` for :class:`OfferDouble`.

    >>> command_name(OfferDouble)
    'offer_double'
    """
    return re.sub(r"(?<!^)(?=[A-Z])", "_", command.__name__).lower()


def state_diagram() -> str:
    """Return the table as a Mermaid state diagram, for the documentation.

    Each pair of phases with a transition between them gets one edge, labelled with
    the commands that lead from one to the other (and their cases), joined with
    "or". The diagram starts at ``[*]``, the match before it exists, and the phases
    that accept no command lead back to ``[*]``.

    :return: The diagram's Mermaid source, without the fence.

    >>> print(state_diagram().splitlines()[1])
        [*] --> GAME_OVER: create_match
    """
    edges: dict[tuple[str, str], list[str]] = {}
    for row in TRANSITIONS:
        source = "[*]" if row.phase is None else row.phase.name
        label = command_name(row.command) + (f" ({row.case})" if row.case else "")
        edges.setdefault((source, row.next_phase.name), []).append(label)
    lines = ["stateDiagram-v2"]
    lines += [
        f"    {source} --> {target}: {' or '.join(labels)}"
        for (source, target), labels in edges.items()
    ]
    lines += [f"    {phase.name} --> [*]" for phase in Phase if not _ACCEPTED[phase]]
    return "\n".join(lines)
