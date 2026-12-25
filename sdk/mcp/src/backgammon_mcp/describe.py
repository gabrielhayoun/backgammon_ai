"""From the platform's wire models to the views a model reads (BG-61).

Everything here is a translation, and none of it a rule: the wire models speak of
``white`` and ``black`` with each side counting from its own end, and the views speak of
``you`` and ``opponent`` on the bot's own numbering, the one its legal plays use. The
protocol gives the checkers of a side as 26 slots in that side's own numbering, so the
opponent's point ``p`` stands on the bot's point ``25 - p``.

The tool names a decision allows come from here too, because the Bot API names commands
(``offer_resign``) and a model calls tools (``offer_resignation``).
"""

from collections.abc import Mapping, Sequence
from typing import Final

from backgammon_mcp.notation import write_play
from backgammon_mcp.views import (
    Board,
    Counts,
    Cube,
    LegalPlays,
    MatchLine,
    MatchList,
    MatchState,
    Owed,
    PlayChoice,
    PointView,
    Score,
    Who,
)
from backgammon_protocol import (
    BotDecision,
    BotMatchDetail,
    BotMatches,
    BotMatchSummary,
    CommandType,
    GameView,
    MatchFormat,
    MoneySession,
    ScoreView,
    SettingsView,
    Side,
)

__all__ = [
    "TOOL_FOR",
    "board_of",
    "format_of",
    "format_of_match",
    "legal_plays_of",
    "line_of",
    "match_list_of",
    "opposite",
    "owed_of",
    "state_of",
    "why_no_double",
]

TOOL_FOR: Final[Mapping[CommandType, str]] = {
    "roll": "roll_dice",
    "submit_play": "make_play",
    "offer_double": "offer_double",
    "respond_double": "respond_to_double",
    "offer_resign": "offer_resignation",
    "respond_resign": "respond_to_resignation",
    "ready": "ready_for_next_game",
}
"""The tool that sends each command of the Bot API."""

_POINTS: Final = range(24, 0, -1)
_BAR: Final = 25
_OFF: Final = 0


def opposite(side: Side) -> Side:
    """Return the other side."""
    return "black" if side == "white" else "white"


def state_of(detail: BotMatchDetail) -> MatchState:
    """Describe a match from its detail, from the bot's seat.

    :param detail: What ``GET /api/v1/bot/matches/{id}/detail`` answered.
    """
    view = detail.state
    game = view.game
    return MatchState(
        match_id=detail.match_id,
        side=detail.side,
        opponent=detail.opponent.display_name,
        format=format_of(view.settings),
        status=detail.status,
        result=detail.result,
        score=_score(view.score, detail.side),
        game_number=view.game_number,
        crawford=view.crawford,
        phase=view.phase,
        board=None if game is None else board_of(game, detail.side),
        resignation=view.resignation,
        owed=None if detail.decision is None else owed_of(detail.decision),
    )


def board_of(game: GameView, side: Side) -> Board:
    """Describe a game's position on ``side``'s own numbering."""
    mine = game.board.white if side == "white" else game.board.black
    theirs = game.board.black if side == "white" else game.board.white
    points = tuple(
        PointView(point=point, owner="you", checkers=mine[point])
        if mine[point]
        else PointView(point=point, owner="opponent", checkers=theirs[_BAR - point])
        for point in _POINTS
        if mine[point] or theirs[_BAR - point]
    )
    return Board(
        points=points,
        bar=Counts(you=mine[_BAR], opponent=theirs[_BAR]),
        borne_off=Counts(you=mine[_OFF], opponent=theirs[_OFF]),
        pips=Counts(you=_pips(mine), opponent=_pips(theirs)),
        on_turn=_who(game.turn, side),
        dice=game.dice,
        cube=Cube(
            value=game.cube.value,
            owner=None if game.cube.owner is None else _who(game.cube.owner, side),
        ),
        position_id=game.position_id,
    )


def owed_of(decision: BotDecision) -> Owed:
    """Describe the decision the bot owes: its kind, its number and its tools."""
    return Owed(
        kind=decision.kind,
        turn_id=decision.turn_id,
        tools=tuple(TOOL_FOR[action] for action in decision.actions),
        legal_plays=None if decision.plays is None else len(decision.plays),
    )


def legal_plays_of(decision: BotDecision) -> LegalPlays:
    """List the legal plays of a play decision, with their notation.

    :param decision: A decision whose ``kind`` is ``play``.
    """
    game = decision.state.game
    return LegalPlays(
        match_id=decision.match_id,
        turn_id=decision.turn_id,
        dice=None if game is None else game.dice,
        plays=tuple(
            PlayChoice(id=play.id, notation=write_play(play))
            for play in decision.plays or ()
        ),
    )


def line_of(summary: BotMatchSummary) -> MatchLine:
    """Describe one line of the bot's match list."""
    return MatchLine(
        match_id=summary.match_id,
        opponent=summary.opponent.display_name,
        format=format_of_match(summary.format),
        score=_score(summary.score, summary.side),
        status=summary.status,
        your_turn=summary.owes_decision,
        result=summary.result,
    )


def match_list_of(page: BotMatches) -> MatchList:
    """Describe a page of the bot's matches."""
    return MatchList(
        matches=tuple(line_of(line) for line in page.matches),
        next_cursor=page.next_cursor,
    )


def format_of(settings: SettingsView) -> str:
    """Say how a match is scored, from its settings."""
    if settings.length is None:
        return _money(settings.jacoby)
    rule = "Crawford rule" if settings.crawford else "no Crawford rule"
    return f"match to {_points(settings.length)} ({rule})"


def format_of_match(match_format: MatchFormat) -> str:
    """Say how a match is scored, from the format it was started with."""
    if isinstance(match_format, MoneySession):
        return _money(match_format.jacoby)
    return f"match to {_points(match_format.length)}"


def why_no_double(decision: BotDecision) -> str:
    """Say why the cube may not be turned, as far as the match's state shows.

    The server decides, and lists ``offer_double`` among a decision's actions when it
    allows it; this only explains its absence, from what the state shows.

    :param decision: A decision that does not list ``offer_double``.
    """
    state = decision.state
    game = state.game
    if decision.kind != "turn":
        return "a double can only be offered at the start of your turn, before rolling"
    if state.settings.max_cube == 1:
        return "doubling is off in this match"
    if state.crawford == "crawford":
        return "this is the Crawford game, in which nobody may double"
    if game is not None and game.cube.owner == opposite(decision.side):
        return "the opponent owns the cube, so only the opponent may double"
    if game is not None and game.cube.value >= state.settings.max_cube:
        return f"the cube is at its limit of {state.settings.max_cube}"
    return "the server does not allow a double now"


def _points(count: int) -> str:
    """Count points: ``1 point``, ``3 points``."""
    return f"{count} point" if count == 1 else f"{count} points"


def _money(jacoby: bool) -> str:
    """Say how a money session is scored."""
    return f"money session ({'Jacoby rule' if jacoby else 'no Jacoby rule'})"


def _score(score: ScoreView, side: Side) -> Score:
    """Return a score from ``side``'s seat."""
    mine, theirs = (
        (score.white, score.black) if side == "white" else (score.black, score.white)
    )
    return Score(you=mine, opponent=theirs)


def _who(side: Side, me: Side) -> Who:
    """Name a side from the seat of ``me``."""
    return "you" if side == me else "opponent"


def _pips(slots: Sequence[int]) -> int:
    """Count a side's pips: each checker's distance to bear off; the bar is 25."""
    return sum(point * slots[point] for point in range(1, _BAR + 1))
