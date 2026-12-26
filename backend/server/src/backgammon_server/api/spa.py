"""Serving the built single-page app, so that one process serves the whole product.

The Docker image (BG-29) builds the frontend with Vite and sets ``BG_STATIC_DIR`` to the
build: the server then answers what is not the API with the app. A request is served as
follows:

- a file of the build is sent as it is: Vite names the files under ``assets/`` after
  their content, so they are cached for ever, and everything else, ``index.html``
  included, must be revalidated (``no-cache``), so that a new release is seen at once;
- a path with no file extension that is not a file is a route of the app, such as
  ``/matches/<id>``: it gets ``index.html``, and the router of the page takes over;
- a path with an extension that is not a file, such as a script that a release removed,
  is a 404, rather than a page of HTML where JavaScript was expected;
- ``/api``, ``/metrics`` and ``/ws`` belong to the server: what the API does not serve
  there is a 404 in its own JSON error, never the app; with the metrics off,
  ``/metrics`` is one of them (BG-74);
- the files are compressed with gzip when the browser accepts it and they are large
  enough to gain from it: sent uncompressed, the scripts made the replay page miss its
  Lighthouse budget on a phone (BG-77). The API's own answers are not compressed, so
  that no secret in a body can be guessed from the size of its compressed form
  (BREACH).

The app is mounted last, so every route of the API wins over it. A socket that no
route of the API takes is refused, like any other unknown socket.
"""

from http import HTTPStatus
from pathlib import Path, PurePosixPath
from typing import Final

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Receive, Scope, Send
from starlette.websockets import WebSocketClose

__all__ = ["ASSETS_DIRECTORY", "INDEX", "SinglePageApp", "mount_single_page_app"]

INDEX: Final = "index.html"
"""The page of the app, which every route of the app is answered with."""

ASSETS_DIRECTORY: Final = "assets"
"""Where Vite writes the files whose names carry their content's hash."""

_SERVER_PATHS: Final = frozenset({"api", "metrics", "ws"})
"""The first segments of the paths that belong to the API, its metrics and its
sockets."""

_COMPRESS_FROM: Final = 500
"""The smallest file, in bytes, worth compressing: below it gzip's own header and
the time it takes cost more than they save."""

_IMMUTABLE: Final = "public, max-age=31536000, immutable"
_REVALIDATE: Final = "no-cache"


class SinglePageApp(StaticFiles):
    """The files of a built single-page app, and its routes answered by its index."""

    def __init__(self, directory: Path) -> None:
        """Serve the build in ``directory``.

        :param directory: The build: ``index.html`` and the files it refers to.
        :raises ValueError: If ``directory`` does not hold ``index.html``.
        """
        if not (directory / INDEX).is_file():
            msg = f"{directory} holds no {INDEX}: it is not a build of the frontend"
            raise ValueError(msg)
        super().__init__(directory=directory)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Serve a request; refuse a socket, which the app has no use for."""
        if scope["type"] == "websocket":
            await WebSocketClose()(scope, receive, send)
            return
        await super().__call__(scope, receive, send)

    async def get_response(self, path: str, scope: Scope) -> Response:
        """Return the file at ``path``, or the index for a route of the app.

        :param path: The path below the mount, without its leading slash.
        :param scope: The request's ASGI scope.
        :raises HTTPException: 404 for a path of the server, or a file that is missing;
            405 for a method other than ``GET`` and ``HEAD``.
        """
        if path.split("/", 1)[0] in _SERVER_PATHS:
            raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
        try:
            response = await super().get_response(path, scope)
        except HTTPException as error:
            if error.status_code != HTTPStatus.NOT_FOUND or PurePosixPath(path).suffix:
                raise
            response = await super().get_response(INDEX, scope)
        immutable = path.startswith(f"{ASSETS_DIRECTORY}/")
        response.headers["Cache-Control"] = _IMMUTABLE if immutable else _REVALIDATE
        return response


def mount_single_page_app(app: FastAPI, directory: Path) -> None:
    """Serve the build in ``directory`` from the root of ``app``.

    Call it after the API's routers are included, since the app answers every path that
    no route took.

    :param app: The API.
    :param directory: The build of the frontend.
    :raises ValueError: If ``directory`` is not a build: it is missing, or holds no
        ``index.html``.
    """
    files = GZipMiddleware(SinglePageApp(directory), minimum_size=_COMPRESS_FROM)
    app.mount("/", files, name="single-page-app")
