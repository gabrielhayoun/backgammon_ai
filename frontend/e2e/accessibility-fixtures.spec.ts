import { expect, test } from "@playwright/test";

import { THEME_PRESETS } from "../src/domain/theme";
import { axeViolations } from "./support/axe";
import { FIXTURE_IDS } from "./support/fixtures";
import { boardsOnPage, playgroundUrl } from "./support/playground";

// axe on every fixture in every preset (BG-17 I003, Q013), on Chromium only, like every
// `*-fixtures.spec.ts` (playwright.config.ts): a page of 66 boards is heavy, and what
// changes from one fixture to the next is the boards' names, not the engine's rendering.

test.describe("axe on every fixture", () => {
  for (const preset of THEME_PRESETS) {
    test(`finds no violations with every fixture in ${preset.theme.name}`, async ({
      page,
    }) => {
      test.slow();
      await page.goto(playgroundUrl({ fixture: "all", preset: preset.id }));
      await expect(boardsOnPage(page, FIXTURE_IDS.length)).toHaveCount(
        FIXTURE_IDS.length,
      );

      expect(await axeViolations(page)).toEqual([]);
    });
  }
});
