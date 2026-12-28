import { defineConfig } from "@playwright/test";

import { BROWSER_PROFILES } from "./e2e/support/profiles";
import { soundOff } from "./e2e/support/sound";
import { BASELINE_FOLDER, FIXTURE_CASES_PROJECT } from "./e2e/support/visual-matrix";

// The browser suite (BG-17): the dev-only board playground on Chromium, Firefox, WebKit
// and an iPhone, with visual baselines and axe scans. `npm run e2e` (`make e2e`) runs it
// here; `make e2e-docker` runs it in the Linux image, the only place where screenshots
// are compared (e2e/support/visual.ts). See the spec's Q006 to Q012.

/** The suite's own dev server port, so it never reuses a `make dev` server on 3000. */
const PORT = 3100;
const BASE_URL = `http://localhost:${String(PORT)}`;
const IN_CI = Boolean(process.env.CI);

/**
 * The specs that walk every fixture (`*-fixtures.spec.ts`: the golden screenshots, axe
 * on 66-board pages, the full list) run on one profile only (spec Q008, Q013): what they
 * add is fixtures, not engines, and their pages are heavy.
 */
const EVERY_FIXTURE_SPECS = /-fixtures\.spec\.ts$/;

/**
 * The specs of the stack suite (`e2e/stack/`, BG-30) play games against a running server:
 * they have a config of their own (`playwright.stack.config.ts`) and no place here, where
 * no server runs, only the dev server's playground. The seeding of `make lighthouse`
 * (`e2e/lighthouse/`, BG-77) needs a server as well, and has its own config, and so do the
 * README's assets (`e2e/readme/`, BG-79) and the shareable clips (`e2e/clip/`, BG-89, which
 * need the folder that `make clip` names: BG-81 found them failing here).
 */
const STACK_SPECS = /[\\/](stack|lighthouse|readme|clip)[\\/]/;

function profile({ name, use }: (typeof BROWSER_PROFILES)[number]) {
  return name === FIXTURE_CASES_PROJECT
    ? { name, use, testIgnore: STACK_SPECS }
    : { name, use, testIgnore: [EVERY_FIXTURE_SPECS, STACK_SPECS] };
}

export default defineConfig({
  testDir: "e2e",
  // No platform suffix: every baseline comes from the Linux image (spec Q010).
  snapshotPathTemplate: `{testDir}/${BASELINE_FOLDER}/{projectName}/{arg}{ext}`,
  fullyParallel: true,
  forbidOnly: IN_CI,
  // In the image and on CI runners, one retry absorbs an infrastructure hang (a WebKit
  // context that never opens under emulation); the report lists such tests as flaky.
  // A real failure fails again: rendering, axe and the playground are deterministic.
  retries: IN_CI ? 1 : 0,
  // In the image and on CI runners, four browsers at a time: more starved the Docker VM
  // (8 GB, amd64 emulation) until pages crashed. Elsewhere, Playwright's default.
  ...(IN_CI ? { workers: 4 } : {}),
  timeout: 60_000,
  reporter: [["list"], ["html", { open: "never" }]],
  // In CI and in the image, a missing baseline fails and is not written; `make
  // e2e-update` passes --update-snapshots to write them.
  updateSnapshots: IN_CI ? "none" : "missing",
  expect: {
    timeout: 10_000,
    toHaveScreenshot: {
      // Two runs in the image are identical; 0.05 only absorbs anti-aliasing noise
      // between machines (spec Q012). Playwright's default, 0.2, would hide real changes.
      threshold: 0.05,
      maxDiffPixels: 0,
      animations: "disabled",
      caret: "hide",
      scale: "css",
    },
  },
  use: {
    baseURL: BASE_URL,
    // Headless WebKit plays the game's Web Audio sounds aloud: every context starts with
    // the sound preference off (BG-85); a spec of the sound opts back in with `soundOn`.
    storageState: soundOff(BASE_URL),
    colorScheme: "light",
    reducedMotion: "reduce",
    trace: "retain-on-failure",
  },
  projects: BROWSER_PROFILES.map(profile),
  webServer: {
    command: `npm run dev -- --port ${String(PORT)}`,
    url: `${BASE_URL}/dev/playground`,
    reuseExistingServer: !IN_CI,
    timeout: 120_000,
  },
});
