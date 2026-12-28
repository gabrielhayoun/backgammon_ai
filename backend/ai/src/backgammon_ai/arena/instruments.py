"""What an LLM bot is built with in a measured run: the calls' collector and the ledger.

A bot that asks a remote model costs money and has calls worth recording. When the
arena builds such a bot for a run that records or guards its spend, it gives the
bot's builder an :class:`Instruments` (BG-82): the
:class:`~backgammon_ai.arena.recording.CallCollector` that holds each call until the
step that made it is recorded, and the :class:`~backgammon_ai.arena.spend.SpendLedger`
that the bot's calls are charged to, and that stops them at the cap. A bot built
without instruments plays unmeasured.
"""

from dataclasses import dataclass

from backgammon_ai.arena.recording import CallCollector, CorpusRef
from backgammon_ai.arena.spend import SpendLedger

__all__ = ["Instruments"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Instruments:
    """The collector and the ledger of one unit of a run.

    :param collector: Holds the unit's calls for its tape, and adds up their cost.
    :param ledger: The run's ledger, shared by every unit; ``None`` when the run does
        not guard its spend.
    :param strategy: The strategy notes the LLM bots read (BG-86): ``none``, ``rag``
        or ``primer``.
    :param strategy_corpus: The folder ``rag`` looks in instead of the packaged notes
        (BG-90); ``None`` for the packaged notes.
    """

    collector: CallCollector
    ledger: SpendLedger | None = None
    strategy: str = "none"
    strategy_corpus: CorpusRef | None = None
