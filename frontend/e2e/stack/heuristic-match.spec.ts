import { expect, test } from "@playwright/test";

import { axeViolations } from "../support/axe";
import { availableBot, HEURISTIC, startAgainstBot } from "../support/bots";

// The milestone's first journey (BG-72, M5's first "done when"): a guest picks the
// Heuristic bot in the picker, plays a match of one point, and the match ends. The dice are
// the server's, as in production, and no seed is needed: the spec reads the legal moves the
// page offers and never assumes a roll (BG-30 Q003; BG-72 spec Q002). A whole game would be
// some sixty turns on each side, so the guest plays a few real turns, with the bot's replies,
// and resigns: the Heuristic bot accepts a resignation of a single game in a match of one
// point, which ends the game and the match (the bot's rule, the server's to decide).

test("a guest picks the Heuristic bot in the picker and plays a match of one point to its end", async ({
  page,
}) => {
  const heuristic = await availableBot(page, HEURISTIC);
  const room = await startAgainstBot(page, heuristic.display_name);
  await expect(room.title).toHaveText(
    new RegExp(
      `^1-point match: Guest [0-9A-F]{4} \\(White\\) against ${heuristic.display_name} \\(Black\\)$`,
    ),
  );

  for (let turn = 0; turn < 3; turn += 1) {
    await room.playATurn();
  }
  await room.untilRollIsOffered();

  // Three turns of the guest, and the bot answered with its own.
  await expect(
    room.moves.filter({ hasText: /^White (played|cannot move)/ }),
  ).toHaveCount(3);
  await expect(
    room.moves.filter({ hasText: /^Black (played|cannot move)/ }).first(),
  ).toBeVisible();

  // The bot accepts the resignation, and the match is over: the room says who won it, the
  // action bar has nothing left to ask, and the match can be replayed.
  await room.resign("single game");
  await expect(room.matchResult).toHaveText("Black won the match, 1 to 0.");
  await expect(room.score).toHaveText("Score: White 0, Black 1, playing to 1");
  await expect(room.roll).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Replay this match" })).toBeVisible();
  expect(await axeViolations(page)).toEqual([]);

  // The finished match is in the guest's history.
  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: "History" })
    .click();
  await expect(
    page.getByRole("list", { name: "Your matches" }).getByRole("listitem"),
  ).toHaveCount(1);
});
