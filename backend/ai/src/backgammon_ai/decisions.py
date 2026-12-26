"""The decisions a match awaits from its seats, and the answers they give (ADR-012).

Policies and agents share one vocabulary:

- a :class:`DecisionRequest` asks one side for one decision: its kind
  (:class:`DecisionKind`), the actions allowed now, and for a play the legal plays,
  numbered by their play ids (ADR-003);
- a :class:`Decision` answers it: one :class:`Action`, with a play id when it plays, and
  optionally a :class:`Comment`: what the seat says about its decision (BG-66).

:func:`pending_decision` builds the request a match awaits, asking the engine for the
legal plays and for whether the cube may be turned, so no rule is written twice.
:func:`forced_decision` spots the requests that allow a single answer,
:func:`check_decision` refuses an answer a request does not allow, and
:func:`to_command` turns a decision into the command the match decider checks.

There is one kind of decision per phase of the match that waits for a side:

======================  ==========================  ==========================
Kind                    Owed by                     Actions
======================  ==========================  ==========================
``roll``                the side on turn            roll, or double first
``play``                the side on turn            play one of the plays
``respond_double``      the doubler's opponent      take or drop
``respond_resign``      the resigning side's        accept or reject
                        opponent
======================  ==========================  ==========================
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Final, Literal

from backgammon_ai.errors import InvalidDecisionError, InvalidRequestError
from backgammon_engine import (
    AcceptResignation,
    Command,
    CubeUnavailableError,
    Dice,
    DropDouble,
    GameState,
    MatchDecider,
    MatchState,
    OfferDouble,
    Phase,
    Play,
    PlayId,
    RejectResignation,
    Roll,
    Side,
    SubmitPlay,
    TakeDouble,
    legal_plays,
)

__all__ = [
    "Action",
    "Comment",
    "CommentKind",
    "Decision",
    "DecisionKind",
    "DecisionRequest",
    "check_decision",
    "forced_decision",
    "pending_decision",
    "to_command",
]


class Action(Enum):
    """What a side does to answer a decision.

    Each action answers one kind of decision (:attr:`DecisionKind.actions`) and stands
    for one command of the engine's match decider.
    """

    ROLL = "roll"
    """Roll the dice, without doubling first."""

    DOUBLE = "double"
    """Offer a double, before rolling."""

    PLAY = "play"
    """Play one of the legal plays, named by its play id."""

    TAKE = "take"
    """Take the double: play on at twice the stake, and own the cube."""

    DROP = "drop"
    """Drop the double: concede the game at the cube's value before the double."""

    ACCEPT = "accept"
    """Accept the resignation: win the game at the level offered."""

    REJECT = "reject"
    """Reject the resignation: play goes on where it stopped."""


class DecisionKind(Enum):
    """What a match awaits from a seat: one kind per phase that waits for a side.

    >>> sorted(action.value for action in DecisionKind.RESPOND_DOUBLE.actions)
    ['drop', 'take']
    """

    ROLL = "roll"
    """The side on turn starts its turn: it rolls, or doubles first when the cube may
    be turned. The match is in ``TURN_START``."""

    PLAY = "play"
    """The side on turn has rolled and plays one of the legal plays. The match is in
    ``AWAITING_PLAY``."""

    RESPOND_DOUBLE = "respond_double"
    """The side on turn has doubled; its opponent takes or drops. The match is in
    ``CUBE_OFFERED``."""

    RESPOND_RESIGN = "respond_resign"
    """The side on turn has offered to resign; its opponent accepts or rejects. The
    match is in ``RESIGN_OFFERED``."""

    @property
    def actions(self) -> frozenset[Action]:
        """The actions that can answer this kind of decision."""
        return _ACTIONS[self]


_ACTIONS: Final = MappingProxyType(
    {
        DecisionKind.ROLL: frozenset({Action.ROLL, Action.DOUBLE}),
        DecisionKind.PLAY: frozenset({Action.PLAY}),
        DecisionKind.RESPOND_DOUBLE: frozenset({Action.TAKE, Action.DROP}),
        DecisionKind.RESPOND_RESIGN: frozenset({Action.ACCEPT, Action.REJECT}),
    }
)


type CommentKind = Literal["comment", "analysis", "notice"]
"""What a comment is: a model's own ``comment`` on its play, a network's ``analysis`` of
the position its play leaves, or the seat's ``notice`` that it fell back (BG-66)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Comment:
    """What a seat says about its decision, in one line of plain text (BG-66).

    The text is whatever the agent produced, so it is untrusted: the server cleans and
    bounds it before it stores or sends it. It is never part of the rules: a decision
    means the same with or without it.

    :param kind: What the line is.
    :param text: The line.
    """

    kind: CommentKind
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Decision:
    """What a side decides: an action, and the play's id when it plays.

    :param action: What the side does.
    :param play_id: For a play, the id of the play chosen: its index in the request's
        plays, which is also its index in
        :func:`~backgammon_engine.movegen.fast.legal_plays`. ``None`` for every other
        action.
    :param comment: What the seat says about the decision, if anything: Claude's
        comment on its play, a network's analysis, the seat's notice. No policy sets
        it, and it never changes what the decision means (ADR-012, BG-66).
    :raises InvalidDecisionError: If a play has no play id or a negative one, or
        another action has one.

    >>> Decision(action=Action.PLAY, play_id=PlayId(2))
    Decision(action=<Action.PLAY: 'play'>, play_id=2, comment=None)
    >>> Decision(action=Action.TAKE).play_id is None
    True
    """

    action: Action
    play_id: PlayId | None = None
    comment: Comment | None = None

    def __post_init__(self) -> None:
        """Refuse a play without a valid play id, and a play id on anything else."""
        if self.action is not Action.PLAY:
            if self.play_id is not None:
                msg = f"only a play has a play id, not {self.action.name}"
                raise InvalidDecisionError(msg)
        elif self.play_id is None:
            msg = "a play names its play id: the index of its play in the request"
            raise InvalidDecisionError(msg)
        elif self.play_id < 0:
            msg = f"play ids are numbered from 0, not {self.play_id}"
            raise InvalidDecisionError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class DecisionRequest:
    """A decision the match awaits from one side, and what may answer it.

    Build it with :func:`pending_decision`, which reads the match's phase and asks
    the engine for the legal plays and whether the cube may be turned. The kind of
    decision, the side that owes it and the game come from the match itself.

    Building a request checks, in this order, that the match has a game in progress,
    that its phase awaits a seat's decision, that the options fit that kind of
    decision (a roll request may leave out ``DOUBLE``, which the cube may forbid, but
    no other action), and that a play request lists at least one play while other
    requests list none. Whether the plays are the legal ones is not checked here: the
    decider checks every play id again.

    :param state: The match, in a phase that awaits a side's decision.
    :param options: The actions allowed now.
    :param plays: For a play request, the legal plays, in the order of
        :func:`~backgammon_engine.movegen.fast.legal_plays`: a play's id is its index.
        Empty for every other request.
    :raises InvalidRequestError: If one of the rules above is broken.
    """

    state: MatchState
    options: frozenset[Action]
    plays: tuple[Play, ...] = ()

    def __post_init__(self) -> None:
        """Check the game, the phase, the options and the plays, in that order."""
        _required(self.state.game, _NO_GAME)
        kind = _KINDS.get(self.state.phase)
        if kind is None:
            awaiting = _listed([phase.name for phase in _KINDS], "and")
            msg = (
                f"no seat owes a decision in {self.state.phase.name}: only "
                f"{awaiting} await one"
            )
            raise InvalidRequestError(msg)
        _check_options(kind, self.options)
        if kind is DecisionKind.PLAY and not self.plays:
            msg = "a play request lists the legal plays it chooses from, but has none"
            raise InvalidRequestError(msg)
        if kind is not DecisionKind.PLAY and self.plays:
            msg = (
                f"only a play request lists plays: this {kind.value} decision has "
                f"{len(self.plays)}"
            )
            raise InvalidRequestError(msg)

    @property
    def kind(self) -> DecisionKind:
        """What is asked, which the match's phase says."""
        return _KINDS[self.state.phase]

    @property
    def side(self) -> Side:
        """The side that owes the decision.

        The side on turn rolls, doubles and plays; its opponent answers its double or
        its offer to resign.
        """
        turn = self.game.turn
        return turn.opponent if self.kind in _ANSWERS_TO_OFFERS else turn

    @property
    def game(self) -> GameState:
        """The game in progress: the board, the side on turn, the cube and the dice."""
        return _required(self.state.game, _NO_GAME)

    def allows(self, decision: Decision) -> bool:
        """Tell whether ``decision`` answers this request.

        :param decision: The answer to check.
        :return: ``True`` if its action is one of the options and, for a play, its
            play id names one of the request's plays.
        """
        if decision.action not in self.options:
            return False
        return decision.play_id is None or decision.play_id < len(self.plays)


_KINDS: Final = MappingProxyType(
    {
        Phase.TURN_START: DecisionKind.ROLL,
        Phase.AWAITING_PLAY: DecisionKind.PLAY,
        Phase.CUBE_OFFERED: DecisionKind.RESPOND_DOUBLE,
        Phase.RESIGN_OFFERED: DecisionKind.RESPOND_RESIGN,
    }
)
"""The phases in which a seat owes the match a decision, and the kind it owes."""

_ANSWERS_TO_OFFERS: Final = frozenset(
    {DecisionKind.RESPOND_DOUBLE, DecisionKind.RESPOND_RESIGN}
)
"""The kinds owed by the opponent of the side on turn, which has made an offer."""

_OPTIONAL: Final = frozenset({Action.DOUBLE})
"""The only action a request may leave out of its kind's: the cube may forbid it."""


_NO_GAME: Final = "a decision request needs a game in progress, and this match has none"


def _required[T](value: T | None, missing: str) -> T:
    """Return ``value``, which the match guarantees; raise if it is missing.

    The match's own checks guarantee what a phase that awaits a decision needs (a
    game in progress, dice while a play is awaited), so for a valid match this only
    raises when there is no game at all. It narrows the optional fields without a
    cast.

    :param value: An optional field of the match.
    :param missing: What the error says if ``value`` is ``None``.
    :raises InvalidRequestError: If ``value`` is ``None``.
    """
    if value is None:
        raise InvalidRequestError(missing)
    return value


def _check_options(kind: DecisionKind, options: frozenset[Action]) -> None:
    """Raise :class:`InvalidRequestError` unless ``options`` fit ``kind``."""
    if not options <= kind.actions:
        answers = _listed(_names(kind.actions), "or")
        others = _listed(_names(options - kind.actions), "or")
        msg = f"a {kind.value} decision is answered by {answers}, not by {others}"
        raise InvalidRequestError(msg)
    required = kind.actions - _OPTIONAL
    if not required <= options:
        msg = (
            f"a {kind.value} decision always allows {_listed(_names(required), 'and')}"
        )
        raise InvalidRequestError(msg)


def _names(actions: Iterable[Action]) -> list[str]:
    """Return the values of ``actions`` in the order :class:`Action` lists them."""
    chosen = set(actions)
    return [action.value for action in Action if action in chosen]


def _listed(texts: Sequence[str], conjunction: str) -> str:
    """Join ``texts`` for a message: ``roll or double``, ``a, b and c``."""
    if len(texts) == 1:
        return texts[0]
    return f"{', '.join(texts[:-1])} {conjunction} {texts[-1]}"


def pending_decision(state: MatchState) -> DecisionRequest | None:
    """Return the decision ``state`` awaits from a seat, or ``None`` if it awaits none.

    The request's options come from the rules, through the engine: a play request
    lists :func:`~backgammon_engine.movegen.fast.legal_plays`, and a roll request
    allows a double only if the match decider would accept one.

    :param state: The match.
    :return: The request; ``None`` before the first game, between games and once
        the match is over, when the next step belongs to the match itself (the next
        game starts with an opening roll the server draws).

    >>> from backgammon_engine import CreateMatch, MatchSettings, SeatId
    >>> settings = MatchSettings(length=3, crawford=True, jacoby=False)
    >>> create = CreateMatch(settings=settings, white=SeatId("a"), black=SeatId("b"))
    >>> decider = MatchDecider()
    >>> pending_decision(decider.fold(decider.decide(None, create))) is None
    True
    """
    kind = _KINDS.get(state.phase)
    if kind is None:
        return None
    game = _required(state.game, _NO_GAME)
    match kind:
        case DecisionKind.ROLL:
            options = _ROLL_OR_DOUBLE if _may_double(state, game.turn) else _ROLL_ONLY
            request = DecisionRequest(state=state, options=options)
        case DecisionKind.PLAY:
            dice = _required(game.dice, "a play is awaited with dice on the board")
            plays = legal_plays(game.board, game.turn, dice)
            request = DecisionRequest(state=state, options=kind.actions, plays=plays)
        case _:
            request = DecisionRequest(state=state, options=kind.actions)
    return request


def forced_decision(request: DecisionRequest) -> Decision | None:
    """Return the only decision ``request`` allows, or ``None`` if it allows a choice.

    A roll is forced when the cube may not be turned, and a play when the roll has a
    single legal play. Answers to offers always have two options.

    :param request: The request to answer.
    :return: The forced decision, or ``None``.
    """
    if request.options == _ROLL_ONLY:
        return Decision(action=Action.ROLL)
    if len(request.plays) == 1:
        return Decision(action=Action.PLAY, play_id=PlayId(0))
    return None


_ROLL_ONLY: Final = frozenset({Action.ROLL})
_ROLL_OR_DOUBLE: Final = frozenset({Action.ROLL, Action.DOUBLE})

_DECIDER: Final = MatchDecider()
"""The match decider asked whether a double would be accepted; it holds no state."""


def _may_double(state: MatchState, side: Side) -> bool:
    """Tell whether ``side``, on turn, may double: ask the decider, change nothing."""
    try:
        _DECIDER.decide(state, OfferDouble(side=side))
    except CubeUnavailableError:
        return False
    return True


def check_decision(request: DecisionRequest, decision: Decision) -> None:
    """Raise :class:`InvalidDecisionError` unless ``request`` allows ``decision``.

    :param request: The request answered.
    :param decision: The answer.
    :raises InvalidDecisionError: If the action is not one of the request's options,
        or a play id names none of its plays. The message says what was allowed.
    """
    if request.allows(decision):
        return
    if decision.play_id is not None and decision.action in request.options:
        msg = (
            f"play id {decision.play_id} names no play: the {len(request.plays)} "
            f"plays are numbered 0 to {len(request.plays) - 1}"
        )
    else:
        msg = (
            f"a {request.kind.value} request allows "
            f"{_listed(_names(request.options), 'or')}; {decision.action.value} is "
            "not one of them"
        )
    raise InvalidDecisionError(msg)


def to_command(
    request: DecisionRequest, decision: Decision, *, roll: Callable[[], Dice]
) -> Command:
    """Return the engine command that ``decision`` stands for.

    The command comes from the side that owes the decision. The match decider checks
    it again when it is run.

    :param request: The request answered.
    :param decision: The answer.
    :param roll: Draws the dice of a roll. It is called only when the decision is to
        roll, so the dice are drawn exactly when they are needed.
    :return: ``Roll``, ``OfferDouble``, ``SubmitPlay``, ``TakeDouble``,
        ``DropDouble``, ``AcceptResignation`` or ``RejectResignation``.
    :raises InvalidDecisionError: If ``request`` does not allow ``decision``.
    """
    check_decision(request, decision)
    side = request.side
    if decision.play_id is not None:
        return SubmitPlay(side=side, play_id=decision.play_id)
    if decision.action is Action.ROLL:
        return Roll(side=side, dice=roll())
    return _ANSWERS[decision.action](side=side)


type _Answer = (
    OfferDouble | TakeDouble | DropDouble | AcceptResignation | RejectResignation
)
"""A command that needs nothing but the side that sends it."""

_ANSWERS: Final[Mapping[Action, type[_Answer]]] = MappingProxyType(
    {
        Action.DOUBLE: OfferDouble,
        Action.TAKE: TakeDouble,
        Action.DROP: DropDouble,
        Action.ACCEPT: AcceptResignation,
        Action.REJECT: RejectResignation,
    }
)
"""The command of each action that needs nothing but the side: neither dice nor a
play id."""
