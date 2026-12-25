"""What the server reads from its environment: the token and the server's address."""

import pytest

from backgammon_mcp.errors import ConfigurationError
from backgammon_mcp.settings import DEFAULT_SERVER_URL, read_settings

TOKEN = "bgb_PLANTEDsecretPLANTEDsecretPLANTEDsecret000"  # noqa: S105


def test_the_token_and_the_servers_address_come_from_the_environment() -> None:
    settings = read_settings(
        {"BG_BOT_TOKEN": TOKEN, "BG_SERVER_URL": "https://bots.example/prefix"}
    )

    assert settings.token == TOKEN
    assert settings.server_url == "https://bots.example/prefix"


@pytest.mark.parametrize(
    "environment",
    [{"BG_BOT_TOKEN": TOKEN}, {"BG_BOT_TOKEN": TOKEN, "BG_SERVER_URL": ""}],
)
def test_an_unset_or_empty_address_is_the_local_server(
    environment: dict[str, str],
) -> None:
    assert read_settings(environment).server_url == DEFAULT_SERVER_URL
    assert DEFAULT_SERVER_URL == "http://localhost:8000"


@pytest.mark.parametrize("environment", [{}, {"BG_BOT_TOKEN": ""}])
def test_a_missing_token_says_where_to_get_one(environment: dict[str, str]) -> None:
    with pytest.raises(ConfigurationError) as raised:
        read_settings(environment)

    message = str(raised.value)
    assert "BG_BOT_TOKEN" in message
    assert "backgammon-bots issue" in message


def test_the_token_is_in_no_repr() -> None:
    assert TOKEN not in repr(read_settings({"BG_BOT_TOKEN": TOKEN}))
