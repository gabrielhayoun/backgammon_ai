import { expect, test } from "@playwright/test";

import { THEME_PRESETS } from "../../src/domain/theme";
import { axeViolations } from "../support/axe";
import { startGame } from "../support/game-room";
import { openFromHeader, playAMatchToItsEnd } from "../support/matches";
import { historyRows, openTheNewestReplay } from "../support/replay";
import { openEditor, SETTINGS_PATH } from "../support/theme-editor";

// axe on the game room (BG-30, FR-401 to FR-405, BG-17 Q013): the same rules as the
// playground's scans (WCAG 2.0 to 2.2 A and AA, best practices and target size; none
// disabled, nothing excluded), on a room that is really played, in each state a person
// meets: the start, a play pending, a checker picked up, the resign levels, the shortcut
// list, and a match that is over. Colours come from the default theme (light, as the
// config sets the scheme). The roll is the server's, so a state is reached through what
// the page offers, never through a known position.
//
// M3's pages follow (BG-46, the milestone's AC 3): the settings, the theme editor, the
// history (with no match, and with one) and the replay (at its first event and at a later
// one, with its shortcut list open), scanned in the production build.

test("the game room has no axe violations while a turn is played", async ({ page }) => {
  const room = await startGame(page);
  await room.untilPlayable();
  expect(await axeViolations(page)).toEqual([]);

  await room.rollForAPlay();
  await expect(room.movable.first()).toBeVisible();
  expect(await axeViolations(page)).toEqual([]);

  await room.movable.first().click();
  await expect(room.destinations.first()).toBeVisible();
  expect(await axeViolations(page)).toEqual([]);

  await page.getByRole("button", { name: "Resign", exact: true }).click();
  await expect(page.getByRole("group", { name: "Resign levels" })).toBeVisible();
  expect(await axeViolations(page)).toEqual([]);

  await page.getByText("Keyboard shortcuts").click();
  await expect(
    page.getByText("put the checker back, or close the choices"),
  ).toBeVisible();
  expect(await axeViolations(page)).toEqual([]);
});

test("the game room has no axe violations once the match is over", async ({ page }) => {
  const room = await startGame(page, { points: 1 });
  await room.untilRollIsOffered();
  await room.resign("single game");
  await expect(room.matchResult).toHaveText("Black won the match, 1 to 0.");

  expect(await axeViolations(page)).toEqual([]);
});

test("the play page has no axe violations, with the bots listed", async ({ page }) => {
  await page.goto("/play");
  // The catalogue has loaded (BG-68): the first bot is chosen and the button is on.
  await expect(page.getByRole("button", { name: "Start the game" })).toBeEnabled();

  expect(await axeViolations(page)).toEqual([]);
});

test("the settings page has no axe violations", async ({ page }) => {
  await page.goto(SETTINGS_PATH);
  await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
  // The whole picker is drawn, as BG-43's scan waits for: Firefox's content process crashed
  // in axe, in the Linux image, when the scan began over a picker still being drawn.
  await expect(
    page.getByRole("group", { name: "Choose a theme" }).getByRole("radio"),
  ).toHaveCount(THEME_PRESETS.length + 1);

  expect(await axeViolations(page)).toEqual([]);
});

test("the theme editor has no axe violations", async ({ page }) => {
  await openEditor(page);

  expect(await axeViolations(page)).toEqual([]);
});

test("the history page has no axe violations, empty or with a match", async ({
  page,
}) => {
  await page.goto("/history");
  await expect(page.getByText("You have not played a match yet.")).toBeVisible();
  expect(await axeViolations(page)).toEqual([]);

  await playAMatchToItsEnd(page, { turns: 1 });
  await openFromHeader(page, "History");
  await expect(historyRows(page)).toHaveCount(1);
  expect(await axeViolations(page)).toEqual([]);
});

test("the replay page has no axe violations while a match is stepped through", async ({
  page,
}) => {
  await playAMatchToItsEnd(page, { turns: 2 });
  const viewer = await openTheNewestReplay(page);
  expect(await axeViolations(page)).toEqual([]);

  await viewer.step("Next event", 2);
  await viewer.step("Next event", 3);
  await page.getByText("Keyboard shortcuts").click();
  await expect(
    page.getByText(/They work while the focus is on these controls/),
  ).toBeVisible();
  expect(await axeViolations(page)).toEqual([]);

  await viewer.button("End").click();
  await expect(viewer.announcement).toHaveText(/: Black wins the match\./);
  expect(await axeViolations(page)).toEqual([]);
});
