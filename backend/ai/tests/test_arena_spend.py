"""The spend ledger and the daily file: the guard of the owner's money (BG-82)."""

import json
import threading
from datetime import date
from pathlib import Path

import pytest

from backgammon_ai.arena.errors import ArenaError, SpendLimitReachedError
from backgammon_ai.arena.spend import DailySpend, SpendLedger, default_ledger_path
from backgammon_ai.errors import InvalidConfigurationError

DAY = date(2026, 12, 25)


def test_a_new_ledger_has_spent_nothing_and_lets_everything_start() -> None:
    ledger = SpendLedger(2.0)

    assert (ledger.limit_usd, ledger.spent_usd, ledger.earlier_usd) == (2.0, 0.0, 0.0)
    assert ledger.can_start()
    ledger.gate()


def test_charges_add_up_and_return_the_running_total() -> None:
    ledger = SpendLedger(2.0)

    assert ledger.charge(0.25) == pytest.approx(0.25)
    assert ledger.charge(0.5) == pytest.approx(0.75)
    assert ledger.spent_usd == pytest.approx(0.75)
    assert ledger.total_usd == pytest.approx(0.75)


def test_the_gate_stops_the_call_at_the_cap_and_names_the_amounts() -> None:
    ledger = SpendLedger(1.0)
    ledger.charge(0.99)
    ledger.gate()
    ledger.charge(0.01)

    with pytest.raises(SpendLimitReachedError, match=r"1\.00.*1\.00") as error:
        ledger.gate()

    assert isinstance(error.value, ArenaError)


def test_a_unit_starts_only_if_the_largest_one_so_far_still_fits() -> None:
    ledger = SpendLedger(1.0)
    ledger.charge(0.7)
    ledger.unit_finished(0.4)
    ledger.unit_finished(0.1)

    assert not ledger.can_start()
    assert SpendLedger(1.0).can_start()
    roomy = SpendLedger(1.0)
    roomy.charge(0.5)
    roomy.unit_finished(0.5)
    assert roomy.can_start()


def test_the_daily_spend_of_earlier_runs_counts_against_the_cap(tmp_path: Path) -> None:
    daily = DailySpend(tmp_path / "spend.json", today=lambda: DAY)
    daily.add(0.9)
    ledger = SpendLedger(1.0, daily=daily)

    assert ledger.earlier_usd == pytest.approx(0.9)
    assert ledger.spent_usd == 0.0
    assert ledger.total_usd == pytest.approx(0.9)
    ledger.charge(0.05)
    assert ledger.total_usd == pytest.approx(0.95)
    ledger.charge(0.05)
    with pytest.raises(SpendLimitReachedError):
        ledger.gate()


def test_a_finished_unit_and_the_close_save_the_spend_to_the_daily_file(
    tmp_path: Path,
) -> None:
    daily = DailySpend(tmp_path / "spend.json", today=lambda: DAY)
    ledger = SpendLedger(5.0, daily=daily)

    ledger.charge(0.25)
    ledger.unit_finished(0.25)
    assert daily.spent_today() == pytest.approx(0.25)
    ledger.charge(0.5)
    ledger.close()
    ledger.close()

    assert daily.spent_today() == pytest.approx(0.75)


def test_threads_charging_together_lose_nothing() -> None:
    ledger = SpendLedger(1_000.0)

    def spend() -> None:
        for _ in range(500):
            ledger.charge(0.01)

    threads = [threading.Thread(target=spend) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert ledger.spent_usd == pytest.approx(40.0)


def test_threads_finishing_units_together_save_every_dollar(tmp_path: Path) -> None:
    daily = DailySpend(tmp_path / "ledger.json", today=lambda: DAY)
    ledger = SpendLedger(1_000.0, daily=daily)
    start = threading.Barrier(8)
    failures: list[BaseException] = []

    def spend() -> None:
        start.wait()
        try:
            for _ in range(40):
                ledger.charge(0.25)
                ledger.unit_finished(0.25)
        except BaseException as error:  # the test reports it below
            failures.append(error)

    threads = [threading.Thread(target=spend) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    ledger.close()

    assert failures == []
    assert ledger.spent_usd == pytest.approx(80.0)
    assert daily.spent_today() == pytest.approx(80.0)


def test_a_halted_ledger_stops_every_call_and_says_why_no_unit_starts() -> None:
    ledger = SpendLedger(1.0)
    ledger.charge(0.6)
    ledger.unit_finished(0.6)

    assert "0.60 dollars" in ledger.no_room()
    assert "0.60 of 1 dollars" in ledger.no_room()
    ledger.halt()
    with pytest.raises(SpendLimitReachedError, match="stopped"):
        ledger.gate()


def test_a_cap_below_zero_is_refused() -> None:
    with pytest.raises(InvalidConfigurationError, match="at least 0"):
        SpendLedger(-1.0)


def test_the_daily_file_keeps_each_day_apart_in_json(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "spend.json"
    today = DailySpend(path, today=lambda: DAY)
    today.add(1.5)
    today.add(0.5)

    tomorrow = DailySpend(path, today=lambda: date(2026, 12, 26))

    assert today.spent_today() == pytest.approx(2.0)
    assert tomorrow.spent_today() == 0.0
    tomorrow.add(0.25)
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "version": 1,
        "days": {"2026-12-25": 2.0, "2026-12-26": 0.25},
    }


def test_a_missing_daily_file_means_nothing_spent(tmp_path: Path) -> None:
    assert DailySpend(tmp_path / "absent.json", today=lambda: DAY).spent_today() == 0.0


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        "[]",
        '{"version": 2, "days": {}}',
        '{"version": 1, "days": []}',
        '{"version": 1, "days": {"2026-12-25": "a lot"}}',
    ],
)
def test_a_daily_file_that_cannot_be_read_is_refused_not_taken_for_zero(
    tmp_path: Path, text: str
) -> None:
    path = tmp_path / "spend.json"
    path.write_text(text, encoding="utf-8")

    with pytest.raises(InvalidConfigurationError, match="spend ledger") as error:
        DailySpend(path, today=lambda: DAY).spent_today()

    assert str(path) in str(error.value)


def test_a_daily_file_that_cannot_be_written_is_an_error(tmp_path: Path) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("a file, not a folder", encoding="utf-8")

    with pytest.raises(InvalidConfigurationError, match="cannot write"):
        DailySpend(blocker / "spend.json", today=lambda: DAY).add(1.0)


def test_the_default_path_follows_the_cache_folder_variable() -> None:
    assert default_ledger_path({"XDG_CACHE_HOME": "/cache"}) == Path(
        "/cache/backgammon-ai/llm-spend.json"
    )
    assert (
        default_ledger_path({}) == Path.home() / ".cache/backgammon-ai/llm-spend.json"
    )
