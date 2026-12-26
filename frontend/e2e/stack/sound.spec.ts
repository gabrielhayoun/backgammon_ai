import { expect, test } from "@playwright/test";

import { PREFERENCES_STORAGE_KEY, soundOn } from "../support/sound";
import { SETTINGS_PATH } from "../support/theme-editor";

// The game's sound effects are Web Audio, and headless WebKit and Firefox play them
// aloud through the machine's speakers (Playwright mutes Chromium only). So every context
// of the suites starts with the sound preference off (`use.storageState` in the configs,
// `e2e/support/sound.ts`, BG-85), and a spec of the sound opts back in. These specs check
// the preference through what the page reports, in whichever browser they run: the
// native runner runs Chromium alone by default, the one browser that is muted.

const BASE_URL = process.env.E2E_BASE_URL ?? "http://localhost:8000";

const SOUND_EFFECTS = { name: "Sound effects" };

test("a page starts with the sound effects off", async ({ page }) => {
  await page.goto(SETTINGS_PATH);

  await expect(page.getByRole("checkbox", SOUND_EFFECTS)).not.toBeChecked();
});

test("a context made by hand starts with the sound effects off too", async ({
  browser,
}) => {
  const other = await browser.newContext();
  try {
    const otherPage = await other.newPage();
    await otherPage.goto(SETTINGS_PATH);

    await expect(otherPage.getByRole("checkbox", SOUND_EFFECTS)).not.toBeChecked();
  } finally {
    await other.close();
  }
});

test("the sound stays off when another preference changes and the page reloads", async ({
  page,
}) => {
  await page.goto(SETTINGS_PATH);
  await page.getByRole("radio", { name: "Midnight" }).check();
  await page.reload();

  await expect(page.getByRole("radio", { name: "Midnight" })).toBeChecked();
  await expect(page.getByRole("checkbox", SOUND_EFFECTS)).not.toBeChecked();
  const stored = await page.evaluate(
    (key) => localStorage.getItem(key),
    PREFERENCES_STORAGE_KEY,
  );
  expect(JSON.parse(stored ?? "{}")).toMatchObject({ sound: false });
});

test.describe("a spec of the sound", () => {
  test.use({ storageState: soundOn(BASE_URL) });

  test("opts back in, and finds the sound effects on", async ({ page }) => {
    await page.goto(SETTINGS_PATH);

    await expect(page.getByRole("checkbox", SOUND_EFFECTS)).toBeChecked();
  });
});
