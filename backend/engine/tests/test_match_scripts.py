"""Complete matches, with scripted dice, replayed through the decider.

Each match was worked out by hand: the dice, the plays, and the events and points the
rules give. The plays are written in the notation of :func:`builders.notation`.
"""

import pytest
from match_builders import (
    ALICE,
    BLACK,
    BOB,
    DECIDER,
    ONE_POINT,
    RUNNERS,
    SPRINT,
    WHITE,
    ScriptedDice,
    submit,
)

from backgammon_engine.dice import Dice
from backgammon_engine.errors import CrawfordCubeError
from backgammon_engine.match.commands import (
    AcceptResignation,
    Command,
    CreateMatch,
    Forfeit,
    OfferDouble,
    OfferResignation,
    RejectResignation,
    Roll,
    StartGame,
    TakeDouble,
)
from backgammon_engine.match.events import (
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
)
from backgammon_engine.state import (
    CrawfordStatus,
    MatchSettings,
    MatchState,
    Phase,
    Score,
    WinLevel,
)


class Script:
    """A match played command by command, keeping its log."""

    def __init__(self, settings: MatchSettings) -> None:
        self.log: list[Event] = []
        self.state: MatchState | None = None
        self.send(CreateMatch(settings=settings, white=ALICE, black=BOB))

    @property
    def match(self) -> MatchState:
        assert self.state is not None
        return self.state

    def send(self, command: Command) -> tuple[Event, ...]:
        events = DECIDER.decide(self.state, command)
        self.log += events
        self.state = DECIDER.fold(events, self.state)
        return events

    def play(self, written: str) -> tuple[Event, ...]:
        return self.send(submit(self.match, written))


def test_a_three_point_match_with_its_crawford_game() -> None:
    dice = ScriptedDice((3, 3), (5, 3), (2, 1), (6, 5), (1, 3), (4, 2))
    match = Script(MatchSettings(length=3, crawford=True, jacoby=False, variant=SPRINT))

    # Game 1: a tie, then White opens with 5-3 and bears both checkers off at once.
    # Black has borne none off: a gammon, 2 points, and White is one point away.
    tie = dice.roll()
    assert match.send(StartGame(opening=tie)) == (OpeningRolled(dice=tie, opener=None),)
    match.send(StartGame(opening=dice.roll()))
    assert match.log[-2] == GameStarted(
        number=1, score=Score(), crawford=CrawfordStatus.NONE
    )
    assert match.play("2/off(5) 2/off(3)")[-1] == GameWon(
        winner=WHITE, level=WinLevel.GAMMON, points=2
    )
    assert match.match.score == Score(white=2)

    # Game 2 is the Crawford game: nobody doubles. White opens with 2-1, Black wins
    # with 6-5 before White bears off its last checker: a single game, 1 point.
    match.send(StartGame(opening=dice.roll()))
    assert match.log[-2] == GameStarted(
        number=2, score=Score(white=2), crawford=CrawfordStatus.CRAWFORD
    )
    match.play("2/off 2/1")
    before = match.match
    with pytest.raises(CrawfordCubeError):
        DECIDER.decide(before, OfferDouble(side=BLACK))
    assert match.match == before
    match.send(Roll(side=BLACK, dice=dice.roll()))
    assert match.play("2/off(6) 2/off(5)")[-1] == GameWon(
        winner=BLACK, level=WinLevel.SINGLE, points=1
    )

    # Game 3 is post-Crawford: the cube is back. Black opens with 3-1; White doubles,
    # Black takes, and White's 4-2 wins a single game on a 2-cube: 4-1, the match.
    match.send(StartGame(opening=dice.roll()))
    assert match.log[-2] == GameStarted(
        number=3, score=Score(white=2, black=1), crawford=CrawfordStatus.POST_CRAWFORD
    )
    match.play("2/off(3) 2/1")
    match.send(OfferDouble(side=WHITE))
    match.send(TakeDouble(side=BLACK))
    match.send(Roll(side=WHITE, dice=dice.roll()))
    assert match.play("2/off(4) 2/off")[1:] == (
        GameWon(winner=WHITE, level=WinLevel.SINGLE, points=2),
        MatchWon(winner=WHITE),
    )

    assert [type(event) for event in match.log] == [
        MatchCreated,
        OpeningRolled,
        GameStarted,
        OpeningRolled,
        PlayMade,
        GameWon,
        GameStarted,
        OpeningRolled,
        PlayMade,
        DiceRolled,
        PlayMade,
        GameWon,
        GameStarted,
        OpeningRolled,
        PlayMade,
        CubeOffered,
        CubeTaken,
        DiceRolled,
        PlayMade,
        GameWon,
        MatchWon,
    ]
    assert match.match.phase is Phase.MATCH_OVER
    assert match.match.winner is WHITE
    assert match.match.score == Score(white=4, black=1)
    assert DECIDER.fold(match.log) == match.match
    assert dice.left() == 0


def test_a_one_point_match_ended_by_resignations() -> None:
    match = Script(ONE_POINT)

    # A one-point match has no Crawford game. White opens with 3-1, offers to resign
    # after rolling, is refused, and must play the same dice.
    match.send(StartGame(opening=Dice(3, 1)))
    assert match.log[-2] == GameStarted(
        number=1, score=Score(), crawford=CrawfordStatus.NONE
    )
    opened = match.match
    match.send(OfferResignation(side=WHITE, level=WinLevel.SINGLE))
    assert match.send(RejectResignation(side=BLACK)) == (ResignRejected(side=BLACK),)
    assert match.match == opened
    match.play("8/5 6/5")

    # Black resigns a gammon before rolling; White accepts: 2 points, the match.
    assert match.send(OfferResignation(side=BLACK, level=WinLevel.GAMMON)) == (
        ResignOffered(side=BLACK, level=WinLevel.GAMMON),
    )
    assert match.send(AcceptResignation(side=WHITE)) == (
        ResignAccepted(side=WHITE),
        GameWon(winner=WHITE, level=WinLevel.GAMMON, points=2),
        MatchWon(winner=WHITE),
    )
    assert match.match.phase is Phase.MATCH_OVER
    assert match.match.score == Score(white=2)
    assert DECIDER.fold(match.log) == match.match


def test_a_money_session_with_the_jacoby_rule() -> None:
    dice = ScriptedDice((6, 5), (2, 1), (3, 2), (4, 1))
    money = MatchSettings(length=None, crawford=False, jacoby=True, variant=RUNNERS)
    session = Script(money)

    # Game 1: White opens with 6-5 and bears both checkers off. A gammon, but the
    # cube is centred, so the Jacoby rule counts it as a single game: 1 point.
    session.send(StartGame(opening=dice.roll()))
    assert session.play("6/off 1/off(5)")[-1] == GameWon(
        winner=WHITE, level=WinLevel.GAMMON, points=1
    )

    # Game 2: White opens with 2-1; Black doubles and White takes. Black's 3-2
    # cannot bear a checker off, and White's 4-1 wins: a gammon on a turned 2-cube
    # counts in full, 4 points.
    session.send(StartGame(opening=dice.roll()))
    session.play("6/4 1/off")
    session.send(OfferDouble(side=BLACK))
    session.send(TakeDouble(side=WHITE))
    session.send(Roll(side=BLACK, dice=dice.roll()))
    session.play("6/3 3/1")
    session.send(Roll(side=WHITE, dice=dice.roll()))
    assert session.play("4/off")[-1] == GameWon(
        winner=WHITE, level=WinLevel.GAMMON, points=4
    )

    # The session never ends by points; Black leaves it, and the score stays.
    between = session.match
    assert between.phase is Phase.GAME_OVER
    assert session.send(Forfeit(side=BLACK)) == (MatchForfeited(side=BLACK),)
    over = session.match
    assert over.phase is Phase.MATCH_OVER
    assert over.winner is WHITE
    assert over.score == Score(white=5)
    assert DECIDER.fold(session.log) == over
    assert dice.left() == 0
