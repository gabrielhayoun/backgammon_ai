import { expect, test } from "@playwright/test";

import { type Side, startGame } from "../support/game-room";

// A hot-seat game (BG-30, FR-111): one person plays both sides on one device. The room
// asks each side in turn, the player cards say whose turn it is, and a resignation that
// the other side accepts ends a 1-point match. The sides' dice are the server's, so the
// test plays whatever the roll allows; only the order of the sides is known, and it must
// alternate.

test("two players take turns on one device, and a resignation ends the match", async ({
  page,
}) => {
  const room = await startGame(page, { opponent: "hot-seat", points: 1 });
  await expect(room.title).toHaveText("1-point match, in hot-seat");
  await expect(room.score).toHaveText("Score: White 0, Black 0, playing to 1");

  // Against a bot the server starts each game; in hot-seat the person says when.
  await room.untilPlayable();
  await room.startTheGame();

  const sides: Side[] = [];
  for (let turn = 0; turn < 4; turn += 1) {
    await room.untilPlayable();
    const side = await room.whoseTurn();
    sides.push(side);
    await expect(room.playerCard(side)).toContainText("To play");
    await room.playATurn();
  }

  // The turns alternate between the sides, and both sides played.
  expect(sides[1]).not.toBe(sides[0]);
  expect(sides[2]).toBe(sides[0]);
  expect(sides[3]).toBe(sides[1]);
  await expect(
    room.moves.filter({ hasText: /^White (played|cannot move)/ }),
  ).toHaveCount(2);
  await expect(
    room.moves.filter({ hasText: /^Black (played|cannot move)/ }),
  ).toHaveCount(2);

  // The side to play resigns; the other side, on the same device, accepts.
  await room.untilPlayable();
  const resigning = await room.whoseTurn();
  const winner = resigning === "White" ? "Black" : "White";
  await room.resign("single game");
  await expect(room.decision).toContainText(`${winner}: ${resigning} offers to resign`);
  await room.acceptTheResignation();

  await expect(room.matchResult).toHaveText(`${winner} won the match, 1 to 0.`);
  await expect(room.score).toHaveText(
    winner === "White"
      ? "Score: White 1, Black 0, playing to 1"
      : "Score: White 0, Black 1, playing to 1",
  );
});
