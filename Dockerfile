# The platform's image (BG-29): one uvicorn worker that serves the API, the match
# sockets and the built single-page app, as a user that is not root. Build it from the
# repository root: `docker build .` makes the production image, the last stage, and
# `make docker-up` builds what compose.yaml names. Compose builds the `server-dev` and
# `web-dev` stages for development (compose.override.yaml).
#
# Stages:
#   frontend-deps  Node and the frontend's locked dependencies
#   frontend-build the production bundle: frontend/dist
#   web-dev        Vite's dev server, for compose.override.yaml
#   uv             Python with uv, the base of both virtual environments
#   venv-release   the server's dependency closure and the workspace packages, as wheels
#   venv-dev       the same, with the packages editable, for the reload
#   server-base    slim Python and the non-root user
#   server-dev     the server with reload, for compose.override.yaml
#   server         the production image
#
# Base images are official ones, at exact tags that were published at least 14 days
# before the day the ticket was written (2026-12-24); the spec's Q004 lists the dates.
# Nothing in a layer is a secret: Compose passes the settings at run time.

ARG NODE_IMAGE=node:24.23.0-trixie-slim
ARG PYTHON_IMAGE=python:3.13.17-slim-trixie
ARG UV_VERSION=0.12.20

# --------------------------------------------------------------------------- frontend
# On a network that intercepts TLS, the Makefile passes the host's root certificate (the
# file that NODE_EXTRA_CA_CERTS names) as the optional secret `ca`: only the steps that
# download see it, and no layer keeps it. Elsewhere the secret is empty and ignored.
FROM ${NODE_IMAGE} AS frontend-deps
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN --mount=type=secret,id=ca,required=false \
    --mount=type=cache,target=/root/.npm \
    if [ -s /run/secrets/ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/ca; fi; \
    npm ci --no-audit --no-fund

# The type-check of the build reads the board fixtures, which sit beside the frontend
# at the same relative place as in the repository.
FROM frontend-deps AS frontend-build
COPY contracts/fixtures/ /app/contracts/fixtures/
COPY frontend/ ./
RUN npm run build

# Vite writes its cache into node_modules, so the user that runs it owns that folder.
# The sources are copied in, and compose.override.yaml mounts the live ones over them.
FROM frontend-deps AS web-dev
RUN chown node:node node_modules
COPY --chown=node:node contracts/fixtures/ /app/contracts/fixtures/
COPY --chown=node:node frontend/ ./
USER node
ENV BG_DEV_API_URL=http://app:8000
EXPOSE 3000
CMD ["npx", "vite", "--host", "0.0.0.0"]

# --------------------------------------------------------------------------- python
# uv installs from the lockfile only (--frozen) and only the server's dependency
# closure (--package), with its llm extra (--extra llm): the providers' SDKs that the
# Claude bots call through when BG_ANTHROPIC_API_KEY is set (BG-65), and the ChatGPT bots
# when BG_OPENAI_API_KEY is (BG-84): the extra holds both. The dev tools and
# every workspace package outside the closure, such as the training package of M4,
# never reach the image. The environment is built at the path it
# runs from, and the server stages use the same Python as this one, so it moves as it is.
FROM ${PYTHON_IMAGE} AS uv
ARG UV_VERSION
ENV PIP_ROOT_USER_ACTION=ignore PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1
RUN --mount=type=secret,id=ca,required=false \
    if [ -s /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi; \
    pip install --no-cache-dir "uv==${UV_VERSION}"
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY backend/ backend/

FROM uv AS venv-release
RUN --mount=type=secret,id=ca,required=false \
    --mount=type=cache,target=/root/.cache/uv \
    if [ -s /run/secrets/ca ]; then export SSL_CERT_FILE=/run/secrets/ca; fi; \
    uv sync --frozen --no-dev --no-editable --package backgammon-server --extra llm

# Editable: the environment points at /app/backend, where compose.override.yaml mounts
# the working tree, so uvicorn's reload sees every edit.
FROM uv AS venv-dev
RUN --mount=type=secret,id=ca,required=false \
    --mount=type=cache,target=/root/.cache/uv \
    if [ -s /run/secrets/ca ]; then export SSL_CERT_FILE=/run/secrets/ca; fi; \
    uv sync --frozen --no-dev --package backgammon-server --extra llm

# --------------------------------------------------------------------------- runtime
# The user has a fixed numeric id, so that an orchestrator can check that it is not
# root, and no home folder or shell. Nothing writes to the image at run time: the
# bytecode is compiled at build time, and Compose gives the container a read-only root
# file system with a small /tmp.
FROM ${PYTHON_IMAGE} AS server-base
RUN groupadd --system --gid 10001 backgammon \
    && useradd --system --uid 10001 --gid backgammon --no-create-home \
        --shell /usr/sbin/nologin backgammon
WORKDIR /app
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
EXPOSE 8000
# The health check asks the server itself, with the Python that is already here, since
# the image has no curl. The server listens on port 8000.
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request as r; r.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=2)"]

FROM server-base AS server-dev
COPY --from=venv-dev /opt/venv /opt/venv
COPY backend/ backend/
CMD ["uvicorn", "backgammon_server.main:create_app", "--factory", "--reload", \
     "--reload-dir", "/app/backend", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

# BG_STATIC_DIR makes the server serve the built app beside the API. The environment is
# production's: secure cookies, no allowed origin until the deployment sets
# BG_ALLOWED_ORIGINS, and no start without BG_DATABASE_URL (BG-37). For plain HTTP on a
# developer's machine, BG_ENV and BG_COOKIE_SECURE are set as compose.yaml does. The server
# logs each request itself (BG-73), so uvicorn's access log is off.
FROM server-base AS server
COPY --from=venv-release /opt/venv /opt/venv
COPY --from=frontend-build /app/frontend/dist /app/static
ENV BG_STATIC_DIR=/app/static
CMD ["uvicorn", "backgammon_server.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
