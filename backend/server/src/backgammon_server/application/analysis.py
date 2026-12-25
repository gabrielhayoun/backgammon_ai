"""Position analysis for the use cases: which positions are valued, and which are exact.

Two readers ask the :class:`~backgammon_server.application.ports.PositionAnalyser` for
the network's chances (spec BG-64): the replay, one analysis for every frame of a page
(:func:`analyse_frames`), and the commentary of the network bots (BG-66), the
analysis of one state (:func:`analyse_state`). Both go through here, so the network has
one path in.

**The position of a frame** is its game's board with the side on turn about to roll
(:func:`position_to_analyse`). A play passes the turn, so the frame after it shows the
position the next roll starts from; a roll, an offer of the cube and its answer, an
offer of a resignation and its rejection change neither the board nor the side on
turn, so they repeat the position they follow.

**The end of a game is exact.** A game ends in two events, its cause and ``GameWon``: a
play that bears off the last checker, a dropped double or an accepted resignation, then
the result. The cause, ``GameWon`` and a ``MatchWon`` after it carry the result of the
game, read from the ``GameWon`` event, because a drop and a resignation end a game on a
board that is still in play. The network is never asked about them.
"""

from collections.abc import Mapping, Sequence

from backgammon_engine import GameWon, MatchState, MatchWon, Phase
from backgammon_server.application.catch_up import FoldedEvent
from backgammon_server.application.chances import AnalysisPosition, PositionAnalysis
from backgammon_server.application.ports import PositionAnalyser

__all__ = ["analyse_frames", "analyse_state", "position_to_analyse"]

_OVER = frozenset({Phase.GAME_OVER, Phase.MATCH_OVER})
"""The phases of a state that has no position to value: a game or the match is over."""


def position_to_analyse(state: MatchState) -> AnalysisPosition | None:
    """Return the position a match state shows, or ``None`` if it shows none.

    :param state: The match.
    :return: The game's board with the side on turn on roll; ``None`` before a game's
        board is set up (before the first game, between games, after a tied opening
        roll) and once a game or the match is over.
    """
    game = state.game
    if game is None or state.phase in _OVER:
        return None
    return AnalysisPosition(board=game.board, on_roll=game.turn)


async def analyse_state(
    analyser: PositionAnalyser, state: MatchState
) -> PositionAnalysis | None:
    """Return the analysis of the position a match state shows, for the commentary.

    :param analyser: The port to the network.
    :param state: The match, for example after a bot's play.
    :return: Both sides' chances; ``None`` when the state shows no position, or the
        analyser cannot answer.
    """
    position = position_to_analyse(state)
    if position is None:
        return None
    analyses = await analyser.analyse([position])
    return None if analyses is None else analyses[0]


async def analyse_frames(
    analyser: PositionAnalyser | None,
    log: Sequence[FoldedEvent],
    frames: Sequence[FoldedEvent],
) -> Mapping[int, PositionAnalysis]:
    """Return the analysis of each frame of a page that has one, by ``seq``.

    The page's distinct positions go to the analyser in one call, in order of first
    appearance. The page is all or nothing: with no analyser, or one that cannot
    answer, no frame is analysed, not even the exact results of finished games.

    :param analyser: The port to the network, or ``None`` when there is no network.
    :param log: The whole match's events with the match after each, in ``seq`` order:
        a game's end is read from it, even when the page stops short of it.
    :param frames: The page: some of the log's events, in order.
    :return: The analyses by ``seq``; a frame with no position is not in it.
    """
    if analyser is None:
        return {}
    exact = _results(log)
    positions: dict[int, AnalysisPosition] = {}
    for frame in frames:
        seq = frame.recorded.seq
        if seq not in exact and (position := position_to_analyse(frame.state)):
            positions[seq] = position
    distinct = list(dict.fromkeys(positions.values()))
    values: Mapping[AnalysisPosition, PositionAnalysis] = {}
    if distinct:
        analyses = await analyser.analyse(distinct)
        if analyses is None:
            return {}
        values = dict(zip(distinct, analyses, strict=True))
    wanted = {frame.recorded.seq for frame in frames}
    return {
        **{seq: values[position] for seq, position in positions.items()},
        **{seq: result for seq, result in exact.items() if seq in wanted},
    }


def _results(log: Sequence[FoldedEvent]) -> dict[int, PositionAnalysis]:
    """Return the exact result of the frames that end a game, by ``seq``.

    Each ``GameWon`` gives its own frame, the one before it (the play, the drop or the
    resignation that ended the game) and a ``MatchWon`` right after it.
    """
    results: dict[int, PositionAnalysis] = {}
    for index, frame in enumerate(log):
        event = frame.recorded.event
        if not isinstance(event, GameWon):
            continue
        result = PositionAnalysis.decided(event.winner, event.level)
        ended = [index - 1, index]
        if index + 1 < len(log) and isinstance(log[index + 1].recorded.event, MatchWon):
            ended.append(index + 1)
        results.update({log[end].recorded.seq: result for end in ended})
    return results
