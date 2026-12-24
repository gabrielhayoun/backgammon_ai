import { expect, test } from "@playwright/test";

import { THEME_PRESETS } from "../src/domain/theme";
import { axeViolations } from "./support/axe";
import { DRAWING_CASE_IDS } from "./support/fixtures";
import { boardsOnPage, DRAWING_CASES, playgroundUrl } from "./support/playground";

// axe on every profile (BG-17 I003, Q013): every preset, with the five drawing cases on the
// page (between them, every kind of element a board has), and the default page.
// accessibility-fixtures.spec.ts scans every fixture in every preset, on Chromium.

test.describe("axe", () => {
  for (const preset of THEME_PRESETS) {
    test(`finds no violations with the drawing cases in ${preset.theme.name}`, async ({
      page,
    }) => {
      await page.goto(playgroundUrl({ fixture: DRAWING_CASES, preset: preset.id }));
      await expect(boardsOnPage(page, DRAWING_CASE_IDS.length)).toHaveCount(
        DRAWING_CASE_IDS.length,
      );

      expect(await axeViolations(page)).toEqual([]);
    });
  }

  test("finds no violations with the opening in all six presets", async ({ page }) => {
    await page.goto(playgroundUrl());
    await expect(boardsOnPage(page, THEME_PRESETS.length)).toHaveCount(
      THEME_PRESETS.length,
    );

    expect(await axeViolations(page)).toEqual([]);
  });
});
