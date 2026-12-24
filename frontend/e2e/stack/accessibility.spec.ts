import { expect, test } from "@playwright/test";

import { axeViolations } from "../support/axe";
import { startGame } from "../support/game-room";

// axe on the game room (BG-30, FR-401 to FR-405, BG-17 Q013): the same rules as the
// playground's scans (WCAG 2.0 to 2.2 A and AA, best practices and target size; none
// disabled, nothing excluded), on a room that is really played, in each state a person
// meets: the start, a play pending, a checker picked up, the resign levels, the shortcut
// list, and a match that is over. Colours come from the default theme (light, as the
// config sets the scheme). The roll is the server's, so a state is reached through what
// the page offers, never through a known position.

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

test("the play page has no axe violations", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Start the game" })).toBeVisible();

  expect(await axeViolations(page)).toEqual([]);
});
