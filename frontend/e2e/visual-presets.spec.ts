import { test } from "@playwright/test";

import { expectBoardToMatchItsBaseline, skipOutsideTheImage } from "./support/visual";
import { PRESET_CASES } from "./support/visual-matrix";

// Visual baselines on every profile (BG-17 I001): the five drawing cases in all six
// presets, where the presets' colours meet every part of the drawing.

test.describe("every drawing case in every preset", () => {
  skipOutsideTheImage();

  for (const visualCase of PRESET_CASES) {
    test(`${visualCase.fixtureId} in ${visualCase.presetName} matches its baseline`, async ({
      page,
    }) => {
      await expectBoardToMatchItsBaseline(page, visualCase);
    });
  }
});
