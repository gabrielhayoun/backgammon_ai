"""Serving the built single-page app: its files, and its routes by ``index.html``.

Spec BG-29: U001 to U008, and the app's wiring, I001.
"""

from collections.abc import Mapping
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from server_api import PLAIN_BASE_URL, api_for, client_for
from server_harness import Harness
from starlette.websockets import WebSocketDisconnect

from backgammon_server.api.paths import OPENAPI_URL
from backgammon_server.api.spa import ASSETS_DIRECTORY, mount_single_page_app
from backgammon_server.infrastructure.settings import SettingsError
from backgammon_server.main import create_app

INDEX = "<!doctype html><title>Backgammon AI</title><div id=root></div>"
SCRIPT = "console.log('the app');"
MATCH_ID = "0b7a9a5e-4c8e-4ab0-9d39-2f5f0b9e8a10"
IMMUTABLE = "public, max-age=31536000, immutable"


@pytest.fixture
def build(tmp_path: Path) -> Path:
    """A built frontend: its index, one hashed script and a favicon."""
    (tmp_path / ASSETS_DIRECTORY).mkdir()
    (tmp_path / "index.html").write_text(INDEX)
    (tmp_path / ASSETS_DIRECTORY / "index-DWiRAMlp.js").write_text(SCRIPT)
    (tmp_path / "favicon.svg").write_text("<svg/>")
    return tmp_path


def served(build: Path) -> TestClient:
    """The REST API of a harness, with the single-page app mounted over it."""
    app = api_for(Harness(), secure=False)
    mount_single_page_app(app, build)
    return client_for(app, secure=False)


def test_the_root_is_the_index(build: Path) -> None:
    response = served(build).get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.text == INDEX


def test_a_deep_link_of_the_app_is_answered_with_the_index(build: Path) -> None:
    response = served(build).get(f"/matches/{MATCH_ID}")

    assert response.status_code == 200
    assert response.text == INDEX


def test_a_file_of_the_build_is_served_as_it_is(build: Path) -> None:
    client = served(build)

    script = client.get(f"/{ASSETS_DIRECTORY}/index-DWiRAMlp.js")
    favicon = client.get("/favicon.svg")

    assert script.text == SCRIPT
    assert "javascript" in script.headers["content-type"]
    assert favicon.text == "<svg/>"


def test_a_large_file_is_compressed_for_a_browser_that_accepts_gzip(
    build: Path,
) -> None:
    chunk = "console.log('a route of the app');\n" * 100
    (build / ASSETS_DIRECTORY / "replay-Bq3xT0aa.js").write_text(chunk)

    response = served(build).get(
        f"/{ASSETS_DIRECTORY}/replay-Bq3xT0aa.js", headers={"Accept-Encoding": "gzip"}
    )

    assert response.headers["content-encoding"] == "gzip"
    assert int(response.headers["content-length"]) < len(chunk)
    assert response.text == chunk
    assert response.headers["cache-control"] == IMMUTABLE


def test_a_file_is_sent_as_it_is_to_a_browser_without_gzip(build: Path) -> None:
    chunk = "console.log('a route of the app');\n" * 100
    (build / ASSETS_DIRECTORY / "replay-Bq3xT0aa.js").write_text(chunk)

    response = served(build).get(
        f"/{ASSETS_DIRECTORY}/replay-Bq3xT0aa.js",
        headers={"Accept-Encoding": "identity"},
    )

    assert "content-encoding" not in response.headers
    assert response.text == chunk


def test_a_small_file_is_not_worth_compressing(build: Path) -> None:
    response = served(build).get(
        f"/{ASSETS_DIRECTORY}/index-DWiRAMlp.js", headers={"Accept-Encoding": "gzip"}
    )

    assert "content-encoding" not in response.headers
    assert response.text == SCRIPT


def test_the_api_s_own_answers_are_never_compressed(build: Path) -> None:
    response = served(build).get(OPENAPI_URL, headers={"Accept-Encoding": "gzip"})

    assert response.status_code == 200
    assert len(response.content) > 500
    assert "content-encoding" not in response.headers


def test_a_missing_file_is_not_found_rather_than_the_index(build: Path) -> None:
    client = served(build)

    assert client.get(f"/{ASSETS_DIRECTORY}/gone-0000.js").status_code == 404
    assert client.get("/matches/robots.txt").status_code == 404


def test_the_hashed_assets_are_cached_for_ever_and_the_index_never(
    build: Path,
) -> None:
    client = served(build)

    script = client.get(f"/{ASSETS_DIRECTORY}/index-DWiRAMlp.js")
    index = client.get("/")
    deep_link = client.get(f"/matches/{MATCH_ID}")
    favicon = client.get("/favicon.svg")

    assert script.headers["cache-control"] == IMMUTABLE
    assert index.headers["cache-control"] == "no-cache"
    assert deep_link.headers["cache-control"] == "no-cache"
    assert favicon.headers["cache-control"] == "no-cache"


def test_an_unchanged_file_is_answered_not_modified(build: Path) -> None:
    client = served(build)
    first = client.get("/")

    again = client.get("/", headers={"If-None-Match": first.headers["etag"]})

    assert again.status_code == 304
    assert again.headers["cache-control"] == "no-cache"


def test_head_requests_get_the_headers_of_the_page(build: Path) -> None:
    response = served(build).head(f"/matches/{MATCH_ID}")

    assert response.status_code == 200
    assert response.content == b""
    assert int(response.headers["content-length"]) == len(INDEX)


@pytest.mark.parametrize("path", ["/api", "/api/v1/nothing", "/api/v2/health", "/ws"])
def test_a_path_of_the_server_that_does_not_exist_is_a_json_not_found(
    build: Path, path: str
) -> None:
    response = served(build).get(path)

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["code"] == "NOT_FOUND"


def test_the_api_keeps_answering_over_the_app(build: Path) -> None:
    client = served(build)

    health = client.get("/api/v1/health")
    docs = client.get("/api/v1/docs")
    created = client.post("/api/v1/guest-sessions")

    assert health.json() == {"status": "ok"}
    assert docs.status_code == 200
    assert created.status_code == 201


def test_the_app_is_read_only(build: Path) -> None:
    response = served(build).post(f"/matches/{MATCH_ID}")

    assert response.status_code == 405


def test_a_path_cannot_leave_the_build(build: Path) -> None:
    (build.parent / "secret.txt").write_text("secret")

    response = served(build).get("/%2e%2e/secret.txt")

    assert response.status_code == 404
    assert response.text != "secret"


def test_a_socket_of_the_app_is_refused(build: Path) -> None:
    client = served(build)

    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/ws/nothing"):
        pass


def test_a_build_without_an_index_is_refused_at_start_up(tmp_path: Path) -> None:
    app = api_for(Harness(), secure=False)

    with pytest.raises(ValueError, match=r"index\.html"):
        mount_single_page_app(app, tmp_path)


def test_a_folder_that_does_not_exist_is_refused_at_start_up(tmp_path: Path) -> None:
    app = api_for(Harness(), secure=False)

    with pytest.raises(ValueError, match="nowhere"):
        mount_single_page_app(app, tmp_path / "nowhere")


def development(build: Path) -> Mapping[str, str]:
    return {
        "BG_ENV": "development",
        "BG_COOKIE_SECURE": "false",
        "BG_STATIC_DIR": str(build),
    }


def test_the_app_serves_the_build_that_bg_static_dir_names(build: Path) -> None:
    client = TestClient(create_app(development(build)), base_url=PLAIN_BASE_URL)

    assert client.get(f"/matches/{MATCH_ID}").text == INDEX
    assert client.get("/api/v1/health").json() == {"status": "ok"}


def test_without_bg_static_dir_the_app_serves_the_api_alone() -> None:
    client = TestClient(create_app({"BG_ENV": "development"}), base_url=PLAIN_BASE_URL)

    assert client.get("/").status_code == 404
    assert client.get("/api/v1/health").status_code == 200


def test_a_bg_static_dir_without_a_build_stops_the_server_naming_the_variable(
    tmp_path: Path,
) -> None:
    with pytest.raises(SettingsError, match="BG_STATIC_DIR"):
        create_app(development(tmp_path))
