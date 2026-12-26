"""The side channel that tells an agent's caller that a fallback decided (BG-73)."""

import asyncio

from backgammon_ai.fallbacks import report_fallback, watching_fallbacks


def test_a_report_with_nobody_watching_does_nothing() -> None:
    report_fallback("deadline")  # no error, nothing kept


def test_the_watcher_gets_the_reasons_in_order() -> None:
    with watching_fallbacks() as reasons:
        report_fallback("deadline")
        report_fallback("refusal")

    assert reasons == ["deadline", "refusal"]


def test_a_block_that_sees_no_fallback_has_an_empty_list() -> None:
    with watching_fallbacks() as reasons:
        pass

    assert reasons == []


def test_nested_watchers_each_get_their_own_reports() -> None:
    with watching_fallbacks() as outer:
        report_fallback("first")
        with watching_fallbacks() as inner:
            report_fallback("second")
        report_fallback("third")

    assert (outer, inner) == (["first", "third"], ["second"])


def test_two_decisions_at_once_never_see_each_others_reports() -> None:
    async def decide(reason: str, pause: float) -> list[str]:
        with watching_fallbacks() as reasons:
            await asyncio.sleep(pause)
            report_fallback(reason)
            await asyncio.sleep(pause)
        return reasons

    async def both() -> list[list[str]]:
        return list(await asyncio.gather(decide("a", 0.01), decide("b", 0.005)))

    assert asyncio.run(both()) == [["a"], ["b"]]
