# The Linux image of the browser suite (BG-17): visual baselines are made and compared
# only here, so fonts and anti-aliasing never differ between machines. It is the official
# Playwright image at the exact @playwright/test version, so its browsers match the test
# runner; the Makefile reads the version from frontend/package.json. Build it from the
# repository root (`make e2e-image`); frontend/e2e/Dockerfile.dockerignore limits what is
# sent to the frontend and the shared fixtures. The stack suite (BG-30) runs from this
# same image, as the `e2e` service of compose.e2e.yaml, with its own command and config.
ARG PLAYWRIGHT_VERSION
FROM mcr.microsoft.com/playwright:v${PLAYWRIGHT_VERSION}-noble

WORKDIR /repo/frontend

# Dependencies first: this layer stays cached until the lockfile changes. On a network
# that intercepts TLS, the Makefile passes the host's root certificate (the content of
# NODE_EXTRA_CA_CERTS) as the optional secret `npm-ca`: only this step sees it, and the
# image does not keep it. Elsewhere the secret is empty and ignored.
COPY frontend/package.json frontend/package-lock.json ./
RUN --mount=type=secret,id=npm-ca,required=false \
    if [ -s /run/secrets/npm-ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/npm-ca; fi; \
    npm ci --no-audit --no-fund

# The board fixtures the playground shows, at the same place relative to the frontend.
COPY contracts/fixtures/ /repo/contracts/fixtures/
COPY frontend/ ./

# E2E_VISUAL=1 turns the visual comparisons on (e2e/support/visual.ts). CI=1 forbids
# test.only, never reuses a server and never writes a missing baseline.
ENV CI=1 E2E_VISUAL=1

CMD ["npx", "playwright", "test"]
