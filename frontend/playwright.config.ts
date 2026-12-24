import { defineConfig, devices } from "@playwright/test";

import { BASELINE_FOLDER, FIXTURE_CASES_PROJECT } from "./e2e/support/visual-matrix";

// The browser suite (BG-17): the dev-only board playground on Chromium, Firefox, WebKit
// and an iPhone, with visual baselines and axe scans. `npm run e2e` (`make e2e`) runs it
// here; `make e2e-docker` runs it in the Linux image, the only place where screenshots
// are compared (e2e/support/visual.ts). See the spec's Q006 to Q012.

/** The suite's own dev server port, so it never reuses a `make dev` server on 3000. */
const PORT = 3100;
const BASE_URL = `http://localhost:${String(PORT)}`;
const IN_CI = Boolean(process.env.CI);

/** One compact, fixed viewport and scale for the desktop browsers (Desktop Safari's is 2). */
const DESKTOP = { viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 };

/**
 * The specs that walk every fixture (`*-fixtures.spec.ts`: the golden screenshots, axe
 * on 66-board pages, the full list) run on one profile only (spec Q008, Q013): what they
 * add is fixtures, not engines, and their pages are heavy.
 */
const EVERY_FIXTURE_SPECS = /-fixtures\.spec\.ts$/;

function profile(name: string, use: (typeof devices)[string]) {
  return name === FIXTURE_CASES_PROJECT
    ? { name, use }
    : { name, use, testIgnore: EVERY_FIXTURE_SPECS };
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
    colorScheme: "light",
    reducedMotion: "reduce",
    trace: "retain-on-failure",
  },
  projects: [
    profile("chromium", { ...devices["Desktop Chrome"], ...DESKTOP }),
    profile("firefox", { ...devices["Desktop Firefox"], ...DESKTOP }),
    profile("webkit", { ...devices["Desktop Safari"], ...DESKTOP }),
    // 390 CSS px wide: the phone of FR-401, in WebKit like every iOS browser (spec Q007).
    profile("mobile-safari", devices["iPhone 13"]),
  ],
  webServer: {
    command: `npm run dev -- --port ${String(PORT)}`,
    url: `${BASE_URL}/dev/playground`,
    reuseExistingServer: !IN_CI,
    timeout: 120_000,
  },
});
