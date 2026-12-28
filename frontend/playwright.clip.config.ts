import { defineConfig, devices } from "@playwright/test";

import { soundOff } from "./e2e/support/sound";

// The shareable clips (BG-89): `make clip` runs the two specs of `e2e/clip/`, natively in
// Chromium. `boards.spec.ts` draws each position of a recorded game on the app's real board,
// from the Vite dev server that `scripts/clip.ts` started (`CLIP_URL`, port 3189 by
// default), and `video.spec.ts` records the composed pictures to a WebM. One worker, no
// retry.

/** Where the board page answers: the Vite dev server that `scripts/clip.ts` started. */
const BASE_URL = process.env.CLIP_URL ?? "http://localhost:3189";

export default defineConfig({
  testDir: "e2e/clip",
  workers: 1,
  retries: 0,
  timeout: 600_000,
  expect: { timeout: 20_000 },
  reporter: [["line"]],
  outputDir: "clips/.playwright",
  use: {
    ...devices["Desktop Chrome"],
    deviceScaleFactor: 1,
    baseURL: BASE_URL,
    colorScheme: "dark",
    locale: "en-GB",
    timezoneId: "UTC",
    // Headless Chromium, which Playwright mutes, and the app's sound off in every context
    // (BG-85). Never a headed browser, no other engine: WebKit and Firefox play the
    // game's sounds aloud.
    storageState: soundOff(BASE_URL),
    launchOptions: { args: ["--mute-audio"] },
    // Nothing moves between two pictures, so a screenshot never catches a half-way frame.
    reducedMotion: "reduce",
  },
});
