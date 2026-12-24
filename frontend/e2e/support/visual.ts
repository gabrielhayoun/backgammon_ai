import { expect, type Page, test } from "@playwright/test";

import { boardByName, boardName, playgroundUrl } from "./playground";
import { baselineSegments, type VisualCase } from "./visual-matrix";

/**
 * Whether this run compares screenshots: only in the Linux image, which sets
 * `E2E_VISUAL=1`, because fonts and anti-aliasing differ on every other machine
 * (BG-17 Q010).
 */
export const VISUAL_COMPARISONS = process.env.E2E_VISUAL === "1";

/** Why the visual tests are skipped outside the image, and what to run instead. */
export const VISUAL_SKIP_MESSAGE =
  "Visual baselines come from the Linux image: run make e2e-docker to compare " +
  "them, make e2e-update to regenerate them.";

/**
 * Skips every test of the calling `test.describe` outside the Linux image, with
 * {@link VISUAL_SKIP_MESSAGE}.
 */
export function skipOutsideTheImage(): void {
  test.skip(!VISUAL_COMPARISONS, VISUAL_SKIP_MESSAGE);
}

/**
 * Opens a case's board alone on the playground, waits until it is drawn and its fonts
 * are settled, and compares the board's box (never the page) with its baseline
 * (BG-17 L003). Playwright waits for two identical shots before comparing.
 *
 * @param page - A fresh page.
 * @param visualCase - The case to check.
 */
export async function expectBoardToMatchItsBaseline(
  page: Page,
  visualCase: VisualCase,
): Promise<void> {
  await page.goto(
    playgroundUrl({
      fixture: visualCase.fixtureId,
      preset: visualCase.presetId,
      viewer: visualCase.viewer,
      home: visualCase.homeSide,
    }),
  );
  const board = boardByName(
    page,
    boardName(visualCase.fixtureId, visualCase.presetName),
  );
  await expect(board).toBeVisible();
  await page.evaluate(async () => {
    await document.fonts.ready;
  });
  await expect(board).toHaveScreenshot([...baselineSegments(visualCase)]);
}
