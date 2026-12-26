import type { BrowserContextOptions } from "@playwright/test";

// The game's sound effects are synthesised with the Web Audio API (BG-28), and a browser
// that Playwright starts headless still plays them through this machine's speakers:
// Playwright mutes Chromium only, and headless WebKit plays aloud. So every browser
// context of the suites starts with the sound preference off, in the stored preferences
// the app reads at start (`bg.preferences.v1`, `src/shared/preferences`), and a spec that
// tests the sound itself opts back in with `soundOn`. The configs set it for every
// project (`use.storageState`), manual `browser.newContext()` calls included (BG-85).

/** Where the app keeps the player's preferences, in the browser's `localStorage`. */
export const PREFERENCES_STORAGE_KEY = "bg.preferences.v1";

type StorageState = Exclude<NonNullable<BrowserContextOptions["storageState"]>, string>;

/**
 * A browser context's starting storage with the sound effects on or off.
 *
 * Only the sound is stored: the app reads every other preference from its defaults, as a
 * guest's first visit does. It is set once, when the context starts, so a page that
 * changes a preference and reloads keeps it.
 *
 * @param baseURL - The address of the app under test; its origin is the one whose
 *   `localStorage` is seeded.
 * @param sound - Whether the effects play.
 */
export function soundState(baseURL: string, sound: boolean): StorageState {
  return {
    cookies: [],
    origins: [
      {
        origin: new URL(baseURL).origin,
        localStorage: [
          {
            name: PREFERENCES_STORAGE_KEY,
            value: JSON.stringify({ version: 1, sound }),
          },
        ],
      },
    ],
  };
}

/**
 * The starting storage of every context of the suites: the sound off.
 *
 * @param baseURL - The address of the app under test.
 */
export function soundOff(baseURL: string): StorageState {
  return soundState(baseURL, false);
}

/**
 * The starting storage of a spec that tests the sound: `test.use({ storageState:
 * soundOn(baseURL) })`. Nothing plays aloud in an automated run unless a spec asks.
 *
 * @param baseURL - The address of the app under test.
 */
export function soundOn(baseURL: string): StorageState {
  return soundState(baseURL, true);
}
