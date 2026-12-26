// `make e2e-prod` (BG-77): the stack suite's specs, run here, in the browsers installed on
// this machine, against the production build that the app serves, with no Docker. It is
// how the accessibility sweep and the keyboard specs run before the owner's `make
// e2e-stack`. The arguments go to Playwright: `npm run e2e:prod -- accessibility-sweep
// --project=chromium`. `E2E_PROD_PORT` changes the port (8177 by default).

import { spawnSync } from "node:child_process";
import { resolve } from "node:path";

import { startServer, stopServer, untilAnswers } from "./app-server.ts";

const PORT = process.env.E2E_PROD_PORT ?? "8177";
const ORIGIN = `http://localhost:${PORT}`;

const server = startServer(PORT, {
  // Specs that start an exhibition each need a place in the arena, and a pace that a
  // browser can follow (the server's own default, 1.5 s, is slower than a spec needs).
  BG_ARENA_MATCHES: "6",
  BG_ARENA_PACE: "0.5",
});
try {
  await untilAnswers(`${ORIGIN}/api/v1/health`);
  const done = spawnSync(
    "npx",
    [
      "playwright",
      "test",
      "--config",
      "playwright.stack.config.ts",
      "--reporter=line",
      ...process.argv.slice(2),
    ],
    {
      cwd: resolve(import.meta.dirname, ".."),
      env: { ...process.env, E2E_BASE_URL: ORIGIN },
      stdio: "inherit",
    },
  );
  process.exitCode = done.status ?? 1;
} finally {
  await stopServer(server);
}
