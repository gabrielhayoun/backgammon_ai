import { expect, test } from "@playwright/test";

import { defaultThemePreset, THEME_PRESETS } from "../../src/domain/theme";
import {
  asComputedColour,
  boardBedColour,
  openFromHeader,
  playAMatchToItsEnd,
} from "../support/matches";
import { historyRows } from "../support/replay";
import { pageThemeVariable, SETTINGS_PATH } from "../support/theme-editor";

// What a guest keeps (BG-46, M3's UAT-17 and ADR-010): its matches live on the server
// under its cookie, its theme in its browser. Another browser has neither, and starts as
// a new guest. The colours are the presets' own, read from the domain's data, so a
// preset that changes does not break the test. The dice are the server's: nothing here
// assumes a roll.

const DEFAULT_THEME = defaultThemePreset("light").theme;
const MIDNIGHT = THEME_PRESETS.find((preset) => preset.id === "midnight")?.theme;

test("a guest keeps its match in the history and its theme on the board after a reload", async ({
  page,
}) => {
  if (MIDNIGHT === undefined) {
    throw new Error("The Midnight preset is missing.");
  }
  const { matchId } = await playAMatchToItsEnd(page);

  // The board wears the default theme until the guest chooses another.
  expect(await boardBedColour(page)).toBe(asComputedColour(DEFAULT_THEME.board.bed));

  await openFromHeader(page, "Settings");
  await page.getByRole("radio", { name: "Midnight" }).check();
  await expect(page.getByRole("radio", { name: "Midnight" })).toBeChecked();
  expect(await pageThemeVariable(page, "--theme-board-bed")).toBe(MIDNIGHT.board.bed);

  await page.reload();

  // The reload keeps the choice: the picker, the page's variables.
  await expect(page.getByRole("radio", { name: "Midnight" })).toBeChecked();
  expect(await pageThemeVariable(page, "--theme-ui-surface")).toBe(MIDNIGHT.ui.surface);

  // And the match: the history lists it, a reload of the history keeps listing it.
  await openFromHeader(page, "History");
  await expect(historyRows(page)).toHaveCount(1);
  await page.reload();
  await expect(historyRows(page)).toHaveCount(1);
  await expect(historyRows(page).first()).toContainText("1-point match against Random");
  await expect(historyRows(page).first()).toContainText("Lost 0 to 1");

  // The theme is on the board, of the match that was played before the choice, in a page
  // loaded from scratch.
  await page.goto(`/matches/${matchId}`);
  await expect(page.getByText("Black won the match, 1 to 0.")).toBeVisible();
  expect(await boardBedColour(page)).toBe(asComputedColour(MIDNIGHT.board.bed));
  expect(await boardBedColour(page)).not.toBe(
    asComputedColour(DEFAULT_THEME.board.bed),
  );
});

test("a second browser starts as a new guest, with an empty history and the default theme", async ({
  page,
  browser,
}) => {
  const { matchId } = await playAMatchToItsEnd(page, { turns: 0 });
  await openFromHeader(page, "Settings");
  await page.getByRole("radio", { name: "Midnight" }).check();
  await expect(page.getByRole("radio", { name: "Midnight" })).toBeChecked();

  const other = await browser.newContext();
  try {
    const otherPage = await other.newPage();

    // A history of its own, which says whose it is, and is empty.
    await otherPage.goto("/history");
    await expect(
      otherPage.getByRole("heading", { level: 1, name: "Match history" }),
    ).toBeVisible();
    await expect(otherPage.getByText("You have not played a match yet.")).toBeVisible();
    await expect(
      otherPage.getByText(/Your history belongs to this browser/),
    ).toBeVisible();
    await expect(historyRows(otherPage)).toHaveCount(0);

    // The first guest's theme is not its own: it follows the system, the light default.
    await otherPage.goto(SETTINGS_PATH);
    await expect(
      otherPage.getByRole("radio", { name: "Match my system" }),
    ).toBeChecked();
    expect(await pageThemeVariable(otherPage, "--theme-ui-surface")).toBe(
      DEFAULT_THEME.ui.surface,
    );

    // And the first guest's match is not for it to open (ADR-010): a replay opens only for
    // the guest who played the match.
    await otherPage.goto(`/matches/${matchId}/replay`);
    await expect(otherPage.getByRole("alert")).toContainText(
      "This match was not played in this browser.",
    );
  } finally {
    await other.close();
  }

  // The first guest still has both.
  await openFromHeader(page, "History");
  await expect(historyRows(page)).toHaveCount(1);
});
