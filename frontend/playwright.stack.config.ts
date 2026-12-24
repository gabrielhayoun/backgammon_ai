import { defineConfig } from "@playwright/test";

import { BROWSER_PROFILES } from "./e2e/support/profiles";

// The stack suite (BG-30): a guest plays the platform's real server, in the four browser
// profiles, against a stack that is already running: the app image with PostgreSQL
// (`compose.e2e.yaml`, `make e2e-stack`), or any server that serves the app, such as
// `make docker-up` (`E2E_BASE_URL=http://localhost:8000 npm run e2e:stack`). No dev
// server starts here: the page, its API and its sockets come from one origin, as in
// production. See the BG-30 spec, Q001 to Q010.

/** Where the app answers; the Compose runner shares the app's network (spec Q001). */
const BASE_URL = process.env.E2E_BASE_URL ?? "http://localhost:8000";
const IN_CI = Boolean(process.env.CI);

export default defineConfig({
  testDir: "e2e/stack",
  // Every test starts its own guest, in its own browser context, so tests share nothing
  // and never wait for each other (Z302).
  fullyParallel: true,
  forbidOnly: IN_CI,
  // Games are the one place where timing varies, so a failure is retried once in CI; the
  // report lists a test that needed it as flaky.
  retries: IN_CI ? 1 : 0,
  // Four browsers at a time, as the playground suite (BG-17 Q017): more starved the
  // Docker VM under amd64 emulation.
  ...(IN_CI ? { workers: 4 } : {}),
  // A test plays several turns against a bot, through a real network.
  timeout: 120_000,
  expect: { timeout: 15_000 },
  reporter: [
    ["list"],
    ["html", { open: "never", outputFolder: "stack-results/report" }],
  ],
  // Next to the report, so both leave the container in one archive (`make e2e-stack`).
  outputDir: "stack-results/traces",
  use: {
    baseURL: BASE_URL,
    colorScheme: "light",
    // Reduced motion makes the animation queue play at once: faster, and stable (spec Q006).
    reducedMotion: "reduce",
    // A trace of every failed test, kept for the report (the ticket's notes).
    trace: "retain-on-failure",
  },
  projects: BROWSER_PROFILES.map(({ name, use }) => ({ name, use })),
});
