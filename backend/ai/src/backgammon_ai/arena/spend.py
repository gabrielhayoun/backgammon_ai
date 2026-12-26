"""The spend guard: what a run of LLM bots may spend, per run and per day (BG-82).

An LLM bot costs money, so the arena counts every call's cost and stops before a cap
is passed. The cap is in US dollars: the owner's limit of 100 euros a day is read as
100 dollars, since prices are in dollars and 100 dollars stays within 100 euros.

- :class:`SpendLedger` is the running total of one run, shared by every game in it
  and, in a round-robin, by every thread. It guards in three ways: :meth:`~
  SpendLedger.can_start` says whether a game or unit may be scheduled, which it may
  while the largest unit finished so far still fits under the cap;
  :meth:`~SpendLedger.gate` is called before every call to a model and raises
  :class:`~backgammon_ai.arena.errors.SpendLimitReachedError` once the cap is reached,
  so a game in progress stops cleanly; and the spend of earlier runs the same day
  counts against the cap. A run may therefore pass its cap by the calls in flight,
  never more.
- :class:`DailySpend` is the file that remembers the spend of each UTC day, so the cap
  holds across runs. It is read when a run starts and added to as units end. Two runs
  at once each see only what the other has saved: run one at a time.

>>> ledger = SpendLedger(1.0)
>>> ledger.charge(0.25)
0.25
>>> ledger.can_start()
True
"""

import json
import threading
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Final

from backgammon_ai.arena.errors import SpendLimitReachedError
from backgammon_ai.errors import InvalidConfigurationError

__all__ = ["DailySpend", "SpendLedger", "default_ledger_path"]

_VERSION: Final = 1
"""The version of the daily file's document."""


def _utc_today() -> date:
    """Return today's date in UTC."""
    return datetime.now(UTC).date()


def default_ledger_path(environ: Mapping[str, str]) -> Path:
    """Return where the daily ledger lives unless told: the user's cache folder.

    :param environ: The variables, such as :data:`os.environ`; ``XDG_CACHE_HOME`` names
        the cache folder, ``~/.cache`` by default.
    :return: ``backgammon-ai/llm-spend.json`` in it.
    """
    cache = environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(cache) / "backgammon-ai" / "llm-spend.json"


class DailySpend:
    """The file that remembers what was spent each UTC day.

    :param path: The JSON file; its folder is made when the first spend is added.
    :param today: Gives the current UTC date; the clock's by default.
    """

    __slots__ = ("path", "today")

    def __init__(self, path: Path, *, today: Callable[[], date] = _utc_today) -> None:
        """Keep the path and the clock."""
        self.path = path
        self.today = today

    def spent_today(self) -> float:
        """Return what was saved as spent today, in US dollars; 0 without a file.

        :raises InvalidConfigurationError: If the file is not a ledger this code
            wrote: it is refused rather than taken for no spend.
        """
        return self._days().get(self.today().isoformat(), 0.0)

    def add(self, usd: float) -> None:
        """Add ``usd`` to today's spend and save the file.

        :raises InvalidConfigurationError: If the file cannot be read or written.
        """
        days = self._days()
        key = self.today().isoformat()
        days[key] = days.get(key, 0.0) + usd
        document = {"version": _VERSION, "days": days}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(document, indent=1), encoding="utf-8")
            temporary.replace(self.path)
        except OSError as error:
            msg = f"cannot write the spend ledger {self.path}: {error.strerror}"
            raise InvalidConfigurationError(msg) from error

    def _days(self) -> dict[str, float]:
        """Read the spend of each day from the file."""
        if not self.path.exists():
            return {}
        refusal = (
            f"the spend ledger {self.path} is not a ledger this program wrote: fix "
            "or delete it"
        )
        try:
            document: object = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise InvalidConfigurationError(refusal) from error
        if not isinstance(document, dict) or document.get("version") != _VERSION:
            raise InvalidConfigurationError(refusal)
        days = document.get("days")
        if not isinstance(days, dict) or not all(
            isinstance(amount, int | float) and not isinstance(amount, bool)
            for amount in days.values()
        ):
            raise InvalidConfigurationError(refusal)
        return {str(day): float(amount) for day, amount in days.items()}


class SpendLedger:
    """The running total of a run's spend, and the cap it may not pass.

    It is safe to share between threads.

    :param limit_usd: The most the run, with the earlier runs of the day, may spend.
    :param daily: The daily file, when runs share a cap; what it holds for today is
        counted from the start, and this run's spend is saved to it as units end.
    :raises InvalidConfigurationError: If the cap is below 0, or the daily file
        cannot be read.
    """

    __slots__ = (
        "_daily",
        "_halted",
        "_largest_unit",
        "_lock",
        "_save_lock",
        "_saved",
        "_spent",
        "earlier_usd",
        "limit_usd",
    )

    def __init__(self, limit_usd: float, *, daily: DailySpend | None = None) -> None:
        """Read what earlier runs spent today; this run has spent nothing yet."""
        if limit_usd < 0:
            msg = f"a spend cap is at least 0 dollars, not {limit_usd}"
            raise InvalidConfigurationError(msg)
        self.limit_usd = limit_usd
        self._daily = daily
        self.earlier_usd = 0.0 if daily is None else daily.spent_today()
        self._spent = 0.0
        self._saved = 0.0
        self._largest_unit = 0.0
        self._halted = False
        self._lock = threading.Lock()
        self._save_lock = threading.Lock()

    @property
    def spent_usd(self) -> float:
        """What this run has spent so far, in US dollars."""
        with self._lock:
            return self._spent

    @property
    def total_usd(self) -> float:
        """What this run and the earlier runs of the day have spent."""
        with self._lock:
            return self.earlier_usd + self._spent

    def charge(self, usd: float) -> float:
        """Add the cost of one call to the run's spend.

        :param usd: The call's cost, in US dollars.
        :return: This run's spend after it.
        """
        with self._lock:
            self._spent += usd
            return self._spent

    def gate(self) -> None:
        """Stop the call about to be made if the cap is reached or the run halted.

        :raises SpendLimitReachedError: If the day's spend has reached the cap, or
            the run was halted.
        """
        with self._lock:
            spent = self._spent
            halted = self._halted
        if halted:
            msg = "the run was stopped: no further call is made"
            raise SpendLimitReachedError(msg)
        total = self.earlier_usd + spent
        if total >= self.limit_usd:
            msg = (
                f"the spend cap is reached: {total:.2f} dollars spent of "
                f"{self.limit_usd:.2f} (this run {spent:.2f}, earlier runs "
                f"today {self.earlier_usd:.2f})"
            )
            raise SpendLimitReachedError(msg)

    def halt(self) -> None:
        """Stop every call from now on, as the cap does: the run is being stopped."""
        with self._lock:
            self._halted = True

    def no_room(self) -> str:
        """Say why no new game or unit starts: the largest so far would pass the cap."""
        with self._lock:
            largest = self._largest_unit
            total = self.earlier_usd + self._spent
        return (
            f"no new game starts: another as dear as the dearest so far ({largest:.2f} "
            f"dollars) would pass the cap ({total:.2f} of {self.limit_usd:g} dollars "
            "spent)"
        )

    def can_start(self) -> bool:
        """Whether a new game or unit may be scheduled.

        It may while the largest unit finished so far, added to the spend, stays
        within the cap; before any unit has finished nothing is known, so it may.
        """
        with self._lock:
            return self.earlier_usd + self._spent + self._largest_unit <= self.limit_usd

    def unit_finished(self, usd: float) -> None:
        """Note what a finished game or unit cost, and save the spend to the file.

        :param usd: Its cost, which the next ones are scheduled against if it is the
            largest so far.
        """
        with self._lock:
            self._largest_unit = max(self._largest_unit, usd)
        self._save()

    def close(self) -> None:
        """Save what has not been saved yet; call it when the run ends."""
        self._save()

    def _save(self) -> None:
        """Add the spend not yet saved to the daily file, if there is one."""
        if self._daily is None:
            return
        with self._save_lock:
            # Saves are serialised: the file is read, added to and replaced whole, so
            # two threads saving at once would lose a share or trip on its temp file
            # (found by BG-83's money games on threads).
            with self._lock:
                unsaved = self._spent - self._saved
                self._saved = self._spent
            if unsaved > 0:
                self._daily.add(unsaved)
