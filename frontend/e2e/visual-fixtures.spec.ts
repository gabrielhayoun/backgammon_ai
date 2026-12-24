import { test } from "@playwright/test";

import { expectBoardToMatchItsBaseline, skipOutsideTheImage } from "./support/visual";
import { FIXTURE_CASES, isMirrored, type VisualCase } from "./support/visual-matrix";

// Visual baselines on Chromium only (BG-17 I002; playwright.config.ts keeps this spec
// off the other profiles): every engine golden in Classic Tournament, and the five
// drawing cases from Black's side with the home on the left, in Colour-blind Safe.

function title(visualCase: VisualCase): string {
  const orientation = isMirrored(visualCase)
    ? `, ${visualCase.viewer === "black" ? "Black" : "White"} at the bottom and home on the ${visualCase.homeSide},`
    : "";
  return `${visualCase.fixtureId} in ${visualCase.presetName}${orientation} matches its baseline`;
}

test.describe("every fixture, and the drawing cases mirrored", () => {
  skipOutsideTheImage();

  for (const visualCase of FIXTURE_CASES) {
    test(title(visualCase), async ({ page }) => {
      await expectBoardToMatchItsBaseline(page, visualCase);
    });
  }
});
