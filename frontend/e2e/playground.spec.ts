import { expect, test } from "@playwright/test";

import { THEME_PRESETS } from "../src/domain/theme";
import { DRAWING_CASE_IDS } from "./support/fixtures";
import {
  boardByName,
  boardName,
  boardsOnPage,
  DRAWING_CASES,
  expectBoards,
  playgroundUrl,
} from "./support/playground";

// The playground in real browsers (BG-17 I004 to I006): what its URL selects, its form,
// its fallbacks, the width of its boards and the keyboard on a board. The page with all
// 66 fixtures is checked on Chromium only, in playground-fixtures.spec.ts.

test.describe("the board playground", () => {
  test("shows the opening in all six presets side by side by default", async ({
    page,
  }) => {
    await page.goto(playgroundUrl());

    await expect(
      page.getByRole("heading", { level: 1, name: "Board playground" }),
    ).toBeVisible();
    await expectBoards(
      page,
      THEME_PRESETS.map((preset) => boardName("opening", preset.theme.name)),
    );
  });

  test("shows the drawing cases together in one preset", async ({ page }) => {
    await page.goto(playgroundUrl({ fixture: DRAWING_CASES, preset: "midnight" }));

    await expectBoards(
      page,
      DRAWING_CASE_IDS.map((id) => boardName(id, "Midnight")),
    );
  });

  test("takes its selection from the URL, and changes it through its form", async ({
    page,
  }) => {
    await page.goto(playgroundUrl({ fixture: "bear-off", preset: "midnight" }));
    await expect(boardByName(page, "bear-off in Midnight")).toBeVisible();
    await expect(page.getByRole("combobox", { name: "Fixture" })).toHaveValue(
      "bear-off",
    );
    await expect(page.getByRole("combobox", { name: "Preset" })).toHaveValue(
      "midnight",
    );

    await page.getByRole("combobox", { name: "Preset" }).selectOption("High Contrast");
    await page.getByRole("combobox", { name: "Viewer" }).selectOption("Black");
    await page.getByRole("button", { name: "Show" }).click();

    await expect(page).toHaveURL(
      playgroundUrl({
        fixture: "bear-off",
        preset: "high-contrast",
        viewer: "black",
        home: "right",
      }),
    );
    const board = boardByName(page, "bear-off in High Contrast");
    // Black's ace point, seen from Black's side, is point 1.
    await expect(
      board.getByRole("button", { name: "Point 1: 3 Black checkers" }),
    ).toBeVisible();
  });

  test("falls back to the defaults for values it does not know, and says so", async ({
    page,
  }) => {
    await page.goto(playgroundUrl({ fixture: "nope", preset: "dark" }));

    await expect(
      page.getByRole("list", { name: "Notices" }).getByRole("listitem"),
    ).toHaveText([
      'Unknown fixture "nope": showing opening.',
      'Unknown preset "dark": showing all presets.',
    ]);
    await expect(boardsOnPage(page, THEME_PRESETS.length)).toHaveCount(6);
  });

  test("gives a board 405 px, or the whole screen when narrower, and every point at least 24 px", async ({
    page,
  }) => {
    await page.goto(
      playgroundUrl({ fixture: "opening", preset: "classic-tournament" }),
    );
    const board = boardByName(page, "opening in Classic Tournament");
    await expect(board).toBeVisible();

    const screenWidth = page.viewportSize()?.width ?? 0;
    const points = board.getByRole("button", { name: /^Point \d+:/ });
    await expect(points).toHaveCount(24);
    const pointWidths = await Promise.all(
      (await points.all()).map(
        async (point) => (await point.boundingBox())?.width ?? 0,
      ),
    );

    expect((await board.boundingBox())?.width).toBeCloseTo(
      Math.min(405, screenWidth),
      1,
    );
    expect(Math.min(...pointWidths)).toBeGreaterThanOrEqual(24);
  });

  test("moves the focus over a board with the arrow keys", async ({ page }) => {
    await page.goto(
      playgroundUrl({ fixture: "opening", preset: "classic-tournament" }),
    );
    const board = boardByName(page, "opening in Classic Tournament");

    await board.getByRole("button", { name: /^Point 1:/ }).focus();
    await page.keyboard.press("ArrowUp");
    await expect(board.getByRole("button", { name: /^Point 24:/ })).toBeFocused();
    await page.keyboard.press("ArrowRight");
    await expect(board.getByRole("button", { name: /^Black's tray:/ })).toBeFocused();
  });
});
