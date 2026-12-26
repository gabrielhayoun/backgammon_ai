import { expect, test } from "@playwright/test";

import { GameRoom } from "../support/game-room";
import {
  focusBoardTarget,
  moveACheckerByKeyboard,
  playATurnByKeyboard,
  rollForAPlayByKeyboard,
  tabTo,
} from "../support/keyboard";

// A keyboard-only turn (BG-30, FR-402): from the play page to the bot's reply, without
// the pointer. Tab reaches Start, Enter starts the game, R rolls, the arrow keys walk the
// board, Enter picks up a checker and puts it down, Escape and U take a move back, and C
// confirms. Which checker moves is whatever the roll allows: the test reads the names
// the board gives its targets (`, can move`, `, highlighted`).

test("a turn is played with the keyboard alone, and the bot answers it", async ({
  page,
}) => {
  await page.goto("/play");
  await tabTo(page, page.getByRole("button", { name: "Start the game" }));
  await page.keyboard.press("Enter");
  const room = new GameRoom(page);
  await expect(room.title).toBeVisible();
  await room.untilPlayable();

  await playATurnByKeyboard(room);

  // The bot replies, and the keyboard player is asked again.
  await room.untilRollIsOffered();
  await expect(
    room.moves.filter({ hasText: /^White (played|cannot move)/ }),
  ).toHaveCount(1);
  await expect(
    room.moves.filter({ hasText: /^Black (played|cannot move)/ }).first(),
  ).toBeVisible();
});

test("a checker picked up is put back with Escape, and a move is undone with U", async ({
  page,
}) => {
  await page.goto("/play");
  await tabTo(page, page.getByRole("button", { name: "Start the game" }));
  await page.keyboard.press("Enter");
  const room = new GameRoom(page);
  await room.untilPlayable();
  // A roll that allows no move only passes the turn: roll until there is a play.
  await rollForAPlayByKeyboard(room);
  await expect(room.movable.first()).toBeVisible();
  const undo = page.getByRole("button", { name: "Undo" });
  await expect(undo).toBeDisabled();

  // Pick up a checker: its destinations are named, and Escape puts it back.
  await focusBoardTarget(page, /, can move/);
  await page.keyboard.press("Enter");
  await expect(room.destinations.first()).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(room.destinations).toHaveCount(0);

  // Move one checker: Undo wakes, and U takes the move back.
  await moveACheckerByKeyboard(page);
  await expect(undo).toBeEnabled();
  await page.keyboard.press("u");
  await expect(undo).toBeDisabled();
  await expect(room.movable.first()).toBeVisible();
});
