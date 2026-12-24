import { expect, test } from "@playwright/test";

import { startGame } from "../support/game-room";
import { MatchSocketRelay } from "../support/match-socket";

// A reconnect in the middle of a turn (BG-30): the dice are rolled and the play is not
// confirmed when the connection goes. The page reconnects by itself, says hello with the
// last event it applied, and the server sends the decision again, with the same dice and
// the same legal moves: the turn goes on where it stopped.

test("a dropped connection mid-turn resumes with the pending decision", async ({
  page,
}) => {
  const relay = await MatchSocketRelay.attach(page);
  const room = await startGame(page);
  await room.rollForAPlay();
  await expect(room.decision).toContainText("move the checkers, then confirm the play");
  const dice = await room.dice.getAttribute("aria-label");
  await expect(room.movable.first()).toBeVisible();

  const connectionsBefore = relay.connections;
  relay.drop();

  await expect(room.connection).not.toHaveText("Connected.");
  await expect(room.connection).toHaveText("Connected.");
  expect(relay.connections).toBe(connectionsBefore + 1);
  await expect(room.decision).toContainText("move the checkers, then confirm the play");
  await expect(room.dice).toHaveAttribute("aria-label", dice ?? "");
  await expect(room.movable.first()).toBeVisible();
  // Nothing was applied twice: the new connection carried no event again.
  expect(
    relay
      .framesOf("server", "event")
      .filter((frame) => frame.connection > connectionsBefore),
  ).toEqual([]);

  // The turn can be finished, and the bot answers it.
  await room.makeThePlay();
  await room.confirmThePlay();
  await room.untilRollIsOffered();
  await expect(
    room.moves.filter({ hasText: /^Black (played|cannot move)/ }).first(),
  ).toBeVisible();
});

test("a page reloaded mid-turn resumes with the pending decision", async ({ page }) => {
  const room = await startGame(page);
  await room.rollForAPlay();
  const dice = await room.dice.getAttribute("aria-label");

  await page.reload();

  await expect(room.title).toBeVisible();
  await room.untilPlayable();
  await expect(room.decision).toContainText("move the checkers, then confirm the play");
  await expect(room.dice).toHaveAttribute("aria-label", dice ?? "");

  await room.makeThePlay();
  await room.confirmThePlay();
  await room.untilRollIsOffered();
});
