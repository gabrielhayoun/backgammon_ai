import { defineConfig, devices } from "@playwright/test";

import { DEMO_VIEWPORT } from "./e2e/readme/support";
import { soundOff } from "./e2e/support/sound";

// The README's assets (BG-79): `make readme-assets` runs the two specs of `e2e/readme/`,
// natively in Chromium, and `compose.py` turns their screenshots into the animated demo
// and the strip of the themes. The demo plays against the app that
// `scripts/readme-assets.ts` started over the production build with seeded dice
// (`E2E_BASE_URL`); the strip reads the board playground from the Vite dev server that the
// script started too (`E2E_PLAYGROUND_URL`). One worker, no retry: a run that differs from
// the last one is a finding, not noise to hide.

/** Where the demo's app answers: the app that `scripts/readme-assets.ts` started. */
const BASE_URL = process.env.E2E_BASE_URL ?? "http://localhost:8179";

export default defineConfig({
  testDir: "e2e/readme",
  workers: 1,
  retries: 0,
  timeout: 300_000,
  expect: { timeout: 20_000 },
  reporter: [["line"]],
  outputDir: "readme-assets/traces",
  use: {
    ...devices["Desktop Chrome"],
    viewport: DEMO_VIEWPORT,
    deviceScaleFactor: 1,
    baseURL: BASE_URL,
    colorScheme: "light",
    locale: "en-GB",
    timezoneId: "UTC",
    // Headless Chromium, which Playwright mutes, and the app's sound off in every context
    // (BG-85): nobody hears a demo being made. Never a headed browser, no other engine.
    storageState: soundOff(BASE_URL),
    launchOptions: { args: ["--mute-audio"] },
    // Moves land at once, so that a screenshot never catches a checker half way.
    reducedMotion: "reduce",
  },
});
