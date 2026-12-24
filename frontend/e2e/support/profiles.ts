import { devices, type PlaywrightTestProject } from "@playwright/test";

// The four browser profiles of every suite (BG-17 Q006, Q007): the playground's config
// (`playwright.config.ts`) and the stack's (`playwright.stack.config.ts`, BG-30) share
// them, so a profile means the same engine, viewport and scale in both.

/** One compact, fixed viewport and scale for the desktop browsers (Desktop Safari's is 2). */
const DESKTOP = { viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 };

/** A profile's name, which the visual baselines' folders and the reports use. */
export interface BrowserProfile {
  readonly name: string;
  readonly use: NonNullable<PlaywrightTestProject["use"]>;
}

/**
 * Chromium, Firefox, WebKit and an iPhone: 390 CSS px wide, in WebKit like every iOS
 * browser (BG-17 Q007), the phone of FR-401.
 */
export const BROWSER_PROFILES: readonly BrowserProfile[] = [
  { name: "chromium", use: { ...devices["Desktop Chrome"], ...DESKTOP } },
  { name: "firefox", use: { ...devices["Desktop Firefox"], ...DESKTOP } },
  { name: "webkit", use: { ...devices["Desktop Safari"], ...DESKTOP } },
  { name: "mobile-safari", use: devices["iPhone 13"] },
];
