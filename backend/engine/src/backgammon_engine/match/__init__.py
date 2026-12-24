"""The match as an event-sourced aggregate (ADR-004).

A match takes commands and records events:

- its commands (:mod:`~backgammon_engine.match.commands`) are what a seat, or the
  server, asks it to do;
- its events (:mod:`~backgammon_engine.match.events`) are the facts its log records;
- the transition table (:mod:`~backgammon_engine.match.transitions`) says which
  commands each phase accepts, the events they cause and the phase that follows;
- the decider (:mod:`~backgammon_engine.match.decider`) applies the rules: ``decide``
  turns a command into events, ``evolve`` folds an event into the state;
- :mod:`~backgammon_engine.match.scoring` says how much a game is won by and what it
  scores.

A whole match, from its creation to a forfeit:

>>> from backgammon_engine import Dice, MatchSettings, Side
>>> decider = MatchDecider()
>>> settings = MatchSettings(length=5, crawford=True, jacoby=False)
>>> commands = [
...     CreateMatch(settings=settings, white=SeatId("alice"), black=SeatId("bob")),
...     StartGame(opening=Dice(4, 4)),
...     StartGame(opening=Dice(6, 1)),
...     Forfeit(side=Side.BLACK),
... ]
>>> state, log = None, []
>>> for command in commands:
...     events = decider.decide(state, command)
...     state = decider.fold(events, state)
...     log += events
>>> [type(event).__name__ for event in log]
['MatchCreated', 'OpeningRolled', 'GameStarted', 'OpeningRolled', 'MatchForfeited']
>>> state.phase, state.winner
(<Phase.MATCH_OVER: 'match_over'>, <Side.WHITE: 'white'>)
>>> decider.fold(log) == state
True
"""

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
    SeatId,
    StartGame,
    SubmitPlay,
    TakeDouble,
)
from backgammon_engine.match.decider import MatchDecider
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
from backgammon_engine.match.scoring import game_points, win_level
from backgammon_engine.match.transitions import (
    TRANSITIONS,
    Transition,
    accepted_commands,
    command_name,
    state_diagram,
)

__all__ = [
    "TRANSITIONS",
    "AcceptResignation",
    "Command",
    "CreateMatch",
    "CubeDropped",
    "CubeOffered",
    "CubeTaken",
    "DiceRolled",
    "DropDouble",
    "Event",
    "Forfeit",
    "GameStarted",
    "GameWon",
    "MatchCreated",
    "MatchDecider",
    "MatchForfeited",
    "MatchWon",
    "OfferDouble",
    "OfferResignation",
    "OpeningRolled",
    "PlayMade",
    "RejectResignation",
    "ResignAccepted",
    "ResignOffered",
    "ResignRejected",
    "Roll",
    "SeatId",
    "StartGame",
    "SubmitPlay",
    "TakeDouble",
    "Transition",
    "TurnPassed",
    "accepted_commands",
    "command_name",
    "game_points",
    "state_diagram",
    "win_level",
]
