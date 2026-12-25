"""The ``Bot`` protocol: what a bot author writes (BG-51, F004, Q003).

A bot decides; the :class:`~backgammon_bot.runner.BotRunner` does the rest. Each method
answers one kind of decision (``BotDecision.kind``) and is given the whole decision: the
match as it stands (``state``), the side the bot plays, and for a play the legal plays,
numbered. The server decides what is legal and the SDK sends only what it offers, so a
bot cannot make an illegal move; it can only choose among the legal ones.

Every method is asynchronous, so that a bot may call a model or a database to choose,
and so that one runner serves several matches from one event loop. A bot that computes
for long should do it in a thread (``await asyncio.to_thread(...)``): the socket's
keep-alive needs the loop to be free.

Only :meth:`Bot.choose_play` must be written. Subclass :class:`Bot` to inherit the
defaults for the others, which play the plainest game: never double, take every double,
accept every resignation.

>>> import asyncio
>>> from backgammon_bot import Bot
>>> class FirstPlay(Bot):
...     async def choose_play(self, decision):
...         return decision.plays[0]
>>> asyncio.run(FirstPlay().respond_to_double(None))
'take'
"""

from abc import abstractmethod
from typing import Literal, Protocol

from backgammon_protocol import BotDecision, PlayView

__all__ = ["Bot"]


class Bot(Protocol):
    """What the runner asks a bot, one method for each kind of decision."""

    @abstractmethod
    async def choose_play(self, decision: BotDecision) -> PlayView:
        """Choose one of the legal plays of a ``play`` decision.

        :param decision: The decision, whose ``plays`` lists every legal play.
        :return: One of ``decision.plays``; the runner sends its id.
        """

    async def offer_double(
        self,
        decision: BotDecision,  # noqa: ARG002
    ) -> bool:
        """Say whether to double before rolling.

        The runner asks only when the ``turn`` decision lists ``offer_double`` among its
        ``actions``: the cube may not be turned in the Crawford game, when the opponent
        owns it, or at its maximum. The default never doubles.

        :param decision: The ``turn`` decision.
        :return: ``True`` to offer the cube, ``False`` to roll.
        """
        return False

    async def respond_to_double(
        self,
        decision: BotDecision,  # noqa: ARG002
    ) -> Literal["take", "drop"]:
        """Answer a double: take it, or drop it and concede the game.

        Taking plays on at twice the stake. The default takes.

        :param decision: The ``double`` decision.
        """
        return "take"

    async def respond_to_resignation(
        self,
        decision: BotDecision,  # noqa: ARG002
    ) -> bool:
        """Answer the opponent's resignation: accept it, or refuse it and play on.

        Accepting wins the game at the level offered (``decision.state.resignation``).
        The default accepts.

        :param decision: The ``resignation`` decision.
        :return: ``True`` to accept.
        """
        return True

    async def next_game(
        self,
        decision: BotDecision,  # noqa: ARG002
    ) -> None:
        """Be told that a game is over and the next waits for the bot to be ready.

        The runner says ``ready`` once this returns, so a bot may use it to log or to
        prepare. The built-in bots start each game themselves, so against them it is
        never called; it is for matches between two outside bots. The default does
        nothing.

        :param decision: The ``next_game`` decision.
        """
        return None
