import { expect, test } from "@playwright/test";

import { startGame } from "../support/game-room";

// UAT-04 (BG-81): a guest plays the whole 5-point match against the Random bot, to the last
// game, and the match ends with the right score. The driver offers only what the page
// offers, so no illegal move can be made; the dice are the server's. A match is about two
// hundred turns of the guest and takes several minutes, so the spec runs only when asked:
// `E2E_FULL_MATCH=1 make e2e-native ARGS="full-match"`. The other specs of the suite play a
// few turns and resign.

const WHOLE_MATCH = process.env.E2E_FULL_MATCH === "1";

/** The most the match may take, which is far more than its usual seven minutes. */
const MATCH_TIMEOUT_MS = 30 * 60_000;

test("a guest plays a whole 5-point match against the Random bot, and the score is right", async ({
  page,
}) => {
  test.skip(
    !WHOLE_MATCH,
    "a whole match takes minutes: set E2E_FULL_MATCH=1 to play it",
  );
  test.setTimeout(MATCH_TIMEOUT_MS);

  const room = await startGame(page);
  await room.untilPlayable();

  // A turn of the guest at a time, the bot's reply and the next game included, until the
  // room says the match is over. The room shows either something to do or the result.
  for (;;) {
    await expect(room.somethingToDo.first().or(room.matchResult)).toBeVisible();
    if (await room.matchResult.isVisible()) {
      break;
    }
    await room.playATurn();
  }

  const result = (await room.matchResult.textContent()) ?? "";
  const parsed = /^(White|Black) won the match, (\d+) to (\d+)\.$/.exec(result);
  expect(parsed, `the result line: ${result}`).not.toBeNull();
  const [, winner = "", won = "0", lost = "0"] = parsed ?? [];

  // The winner reached the length and the loser did not, and the score line agrees.
  expect(Number(won)).toBeGreaterThanOrEqual(5);
  expect(Number(lost)).toBeLessThan(5);
  const [white, black] = winner === "White" ? [won, lost] : [lost, won];
  await expect(room.score).toHaveText(
    `Score: White ${white}, Black ${black}, playing to 5`,
  );
});
