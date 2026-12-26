import { defineConfig, devices } from "@playwright/test";

// The seeding of `make lighthouse` (BG-77): one spec, in Chromium, against the app that
// `scripts/lighthouse.ts` started over the production build. See `e2e/lighthouse/`.

export default defineConfig({
  testDir: "e2e/lighthouse",
  timeout: 120_000,
  // The dice are random and the machine may be busy: a seeding that fails starts again as a
  // new guest.
  retries: 2,
  expect: { timeout: 15_000 },
  reporter: [["line"]],
  outputDir: "lighthouse-reports/traces",
  use: {
    ...devices["Desktop Chrome"],
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:8177",
    colorScheme: "light",
    // The animation queue plays at once: the seeding does not wait for animations.
    reducedMotion: "reduce",
  },
});
