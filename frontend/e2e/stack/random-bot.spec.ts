import { expect, test } from "@playwright/test";

import { startGame } from "../support/game-room";

// A guest plays the Random bot (BG-30): the default match of 5 points, a few turns whose
// dice nobody knows in advance, then a resignation the bot accepts, which ends the game
// and starts the next one. The whole 5-point match is the manual acceptance run's.

test("a guest plays turns against the Random bot, then resigns a game", async ({
  page,
}) => {
  const room = await startGame(page);
  await expect(room.title).toHaveText(
    /^5-point match: Guest [0-9A-F]{4} \(White\) against Random \(Black\)$/,
  );

  for (let turn = 0; turn < 3; turn += 1) {
    await room.playATurn();
  }
  await room.untilRollIsOffered();

  // Three turns of the guest (a roll that allows no move passes the turn instead of a
  // play), and the bot answered with its own.
  await expect(
    room.moves.filter({ hasText: /^White (played|cannot move)/ }),
  ).toHaveCount(3);
  await expect(
    room.moves.filter({ hasText: /^Black (played|cannot move)/ }).first(),
  ).toBeVisible();

  // The bot accepts a resignation that concedes as much as it could still win: a
  // backgammon, with the sides still in contact, is that much.
  await room.resign("backgammon");
  await expect(
    room.moves.filter({ hasText: /^Black wins a backgammon: 3 points\.$/ }),
  ).toHaveCount(1);
  await expect(room.score).toHaveText("Score: White 0, Black 3, playing to 5");
  await expect(room.moves.filter({ hasText: /^Game 2 started\.$/ })).toHaveCount(1);
});
