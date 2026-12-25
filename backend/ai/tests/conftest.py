"""The AI package's test set-up: no test may reach a provider's API.

Every test runs without ``BG_ANTHROPIC_API_KEY`` and ``BG_OPENAI_API_KEY``, even on a
machine where they are set, and with both SDKs pointed at a local port nothing listens
on, so that a test that forgot its fake transport fails at once instead of spending
money (BG-34, BG-82). The arena's daily spend ledger goes to a temporary folder, so no
test reads or writes the operator's own.
"""

import pytest

NOWHERE = "http://127.0.0.1:9"
"""A base URL on the discard port, where nothing listens: a call fails to connect."""


@pytest.fixture(autouse=True)
def _no_provider_api(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Remove both opponents' keys, point both SDKs nowhere, and isolate the ledger."""
    for name in ("BG_ANTHROPIC_API_KEY", "BG_OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", NOWHERE)
    monkeypatch.setenv("OPENAI_BASE_URL", f"{NOWHERE}/v1")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path_factory.mktemp("cache")))
