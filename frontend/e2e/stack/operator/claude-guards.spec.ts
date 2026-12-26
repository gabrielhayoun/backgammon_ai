import { expect, type Page, test } from "@playwright/test";

import { axeViolations } from "../../support/axe";
import { type GameRoom } from "../../support/game-room";
import {
  availableBot,
  CLAUDE_HAIKU,
  HEURISTIC,
  listBots,
  startAgainstBot,
  untilListed,
} from "../../support/bots";
import {
  fakeAnthropic,
  HAS_FAKE_STACK,
  llmStatus,
  NO_FAKE_STACK,
  operatorSucceeds,
} from "../../support/operator";

// Claude's guards, as the operator uses them (BG-72, M5's second "done when"; BG-65). They
// are global: the kill switch and the day's budget hide Claude from every guest at once,
// and a spent budget stays spent until the next UTC day. So this file is the stack suite's
// one *operator* project (`playwright.stack.config.ts`): it runs alone, one test after the
// other, after every other spec has finished, and the budget test is the last of all.
//
//   1. the kill switch, from the command line (`backgammon-bots llm off`): Claude leaves a
//      fresh picker, and the running match goes on with the heuristic bot, with the notice
//      shown;
//   2. a picker that was opened before the switch: choosing Claude is refused, plainly, the
//      list updates, and a retry with another bot starts a match;
//   3. the budget: one heavy call (the fake endpoint reports millions of output tokens, a
//      real cost in the server's records) spends the day's budget, and the same follows.
//
// The server reads the switch from its database within five seconds, so each test waits
// for the catalogue to say what the operator did.

test.skip(!HAS_FAKE_STACK, NO_FAKE_STACK);
test.describe.configure({ mode: "serial" });

/** What the room says when the switch is on: the server's own words (BG-65). */
const SWITCHED_OFF =
  /Claude Haiku 5\.5 is switched off by the operator: the heuristic bot plays for now\./;
/** What it says when the day's budget is spent. */
const BUDGET_SPENT =
  /Claude Haiku 5\.5 is resting: the day's budget is spent\. The heuristic bot plays until it recovers\./;

/** The most turns a guest plays while it waits for the bot to be asked for a play: a roll that allows no move passes the turn with no decision. */
const MOST_TURNS = 6;

/**
 * Plays turns, with the bot's replies, until something shows. The bot is asked for a play
 * at most once a turn, and not at all when its roll allows no move, so a spec that waits for
 * what the seat says about that play plays on until it is said.
 */
async function playUntil(
  room: GameRoom,
  page: Page,
  done: () => Promise<boolean>,
): Promise<void> {
  await page.getByRole("tab", { name: "Moves" }).click();
  for (let turn = 0; turn < MOST_TURNS && !(await done()); turn += 1) {
    await room.playATurn();
    await room.untilRollIsOffered();
  }
  expect(await done(), `still nothing after ${String(MOST_TURNS)} turns`).toBe(true);
}

/** Output tokens of one heavy reply: at Haiku's price, more than any budget this suite sets. */
const HEAVY_REPLY_OUTPUT_TOKENS = 20_000_000;

test.afterEach(async () => {
  // Whatever a test did, the next one starts with the switch off (Claude allowed).
  await operatorSucceeds("llm", "on");
});

test("the kill switch hides Claude from a fresh picker, and the running match goes on with the heuristic bot", async ({
  page,
  browser,
}) => {
  const claude = await availableBot(page, CLAUDE_HAIKU);
  const room = await startAgainstBot(page, claude.display_name);
  await page.getByRole("tab", { name: "Moves" }).click();
  await room.playATurn();
  await room.untilRollIsOffered();
  await page.getByRole("tab", { name: "Commentary" }).click();
  await expect(
    page.getByRole("list", { name: "Commentary" }).getByRole("listitem").first(),
  ).toContainText("Comment");
  expect((await llmStatus()).switch).not.toBe("on");

  // The operator turns the paid models off.
  const turnedOff = await operatorSucceeds("llm", "off");
  expect(turnedOff.stdout).toContain("The paid models are off");
  await untilListed(page, CLAUDE_HAIKU, false);
  expect((await llmStatus()).switch).toBe("on");

  // A fresh picker, another guest's, no longer lists Claude, and says nothing of it.
  const other = await browser.newContext();
  try {
    const fresh = await other.newPage();
    await fresh.goto("/play");
    const opponents = fresh.getByRole("group", { name: "Opponent" });
    await expect(opponents.getByRole("radio").first()).toBeVisible();
    await expect(opponents.getByRole("radio", { name: /^Claude/ })).toHaveCount(0);
    expect(await axeViolations(fresh)).toEqual([]);
  } finally {
    await other.close();
  }

  // The running match goes on: the turns are played, the bot answers (the heuristic bot
  // now), and the seat's notice is on the page, in the connection's area and in the panel.
  await playUntil(room, page, () => page.getByText(SWITCHED_OFF).first().isVisible());
  await expect(page.getByText(SWITCHED_OFF).first()).toBeVisible();
  await page.getByRole("tab", { name: "Commentary" }).click();
  const notice = page
    .getByRole("list", { name: "Commentary" })
    .getByRole("listitem")
    .filter({ hasText: "Notice" });
  await expect(notice).toContainText(SWITCHED_OFF);
  expect(await axeViolations(page)).toEqual([]);

  // Turned on again, Claude comes back to the picker.
  await operatorSucceeds("llm", "on");
  await untilListed(page, CLAUDE_HAIKU, true);
  expect((await llmStatus()).switch).toBe("off");
});

test("a bot that becomes unavailable is refused on Start, the list updates, and a retry with another bot starts", async ({
  page,
}) => {
  const claude = await availableBot(page, CLAUDE_HAIKU);
  const heuristic = await availableBot(page, HEURISTIC);

  // The guest opens the picker and chooses Claude; then the operator turns it off.
  await page.goto("/play");
  await page.getByRole("radio", { name: claude.display_name, exact: true }).check();
  await page.getByRole("spinbutton", { name: "Points to win" }).fill("1");
  await operatorSucceeds("llm", "off");
  await untilListed(page, CLAUDE_HAIKU, false);

  // Start is refused, in words, and the picker asks the catalogue again: Claude is gone.
  await page.getByRole("button", { name: "Start the game" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "That opponent is not available any more: the list has been updated, choose another one.",
  );
  await expect(
    page.getByRole("radio", { name: claude.display_name, exact: true }),
  ).toHaveCount(0);
  expect(await axeViolations(page)).toEqual([]);

  // The retry: another bot, and the match starts.
  await page.getByRole("radio", { name: heuristic.display_name, exact: true }).check();
  await expect(page.getByRole("alert")).toHaveCount(0);
  await page.getByRole("button", { name: "Start the game" }).click();
  await expect(
    page.getByRole("heading", {
      level: 1,
      name: /^1-point match: .* against Heuristic \(Black\)$/,
    }),
  ).toBeVisible();
});

test("a spent budget hides Claude too, and the running match falls back to the heuristic bot", async ({
  page,
}) => {
  const before = await llmStatus();
  expect(before.spentUsd, "the day's budget is not spent yet").toBeLessThan(
    before.budgetUsd,
  );
  // The switch the last test turned back on reaches the catalogue within five seconds.
  await untilListed(page, CLAUDE_HAIKU, true);
  const claude = await availableBot(page, CLAUDE_HAIKU);
  const room = await startAgainstBot(page, claude.display_name);

  // The next reply of the fake endpoint reports a heavy use of tokens: one call that costs
  // more than the day's budget. It is recorded with the call it answers.
  await fakeAnthropic.nextReplyReports(HEAVY_REPLY_OUTPUT_TOKENS);
  await playUntil(
    room,
    page,
    async () => (await llmStatus()).spentUsd > before.budgetUsd,
  );

  // Claude is hidden from every picker, with the switch still off: it is the budget.
  await untilListed(page, CLAUDE_HAIKU, false);
  expect((await llmStatus()).switch).toBe("off");
  expect((await listBots(page)).some((bot) => bot.id === CLAUDE_HAIKU)).toBe(false);

  // The running match goes on with the heuristic bot, and says why.
  await playUntil(room, page, () => page.getByText(BUDGET_SPENT).first().isVisible());
  await expect(page.getByText(BUDGET_SPENT).first()).toBeVisible();
  await page.getByRole("tab", { name: "Commentary" }).click();
  await expect(
    page
      .getByRole("list", { name: "Commentary" })
      .getByRole("listitem")
      .filter({ hasText: "Notice" }),
  ).toContainText(BUDGET_SPENT);
  expect(await axeViolations(page)).toEqual([]);
});
