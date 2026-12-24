"""The AI package's test set-up: no test may reach the Anthropic API.

Every test runs without ``BG_ANTHROPIC_API_KEY``, even on a machine where it is set,
and with the SDK pointed at a local port nothing listens on, so that a test that
forgot its fake transport fails at once instead of spending money (BG-34).
"""

import pytest

NOWHERE = "http://127.0.0.1:9"
"""A base URL on the discard port, where nothing listens: a call fails to connect."""


@pytest.fixture(autouse=True)
def _no_anthropic_api(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove the Claude opponent's key, and point the SDK nowhere."""
    monkeypatch.delenv("BG_ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", NOWHERE)
