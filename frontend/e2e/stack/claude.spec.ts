import { expect, test } from "@playwright/test";

import { axeViolations } from "../support/axe";
import { availableBot, CLAUDE_HAIKU, listBots, startAgainstBot } from "../support/bots";
import {
  fakeAnthropic,
  HAS_FAKE_STACK,
  llmStatus,
  NO_FAKE_STACK,
} from "../support/operator";

// Claude in the product, through the fake Anthropic API (BG-72, M5's second "done when"):
// the server has an API key and a daily budget, and its Anthropic SDK calls the fake
// endpoint of `compose.e2e.yaml` (`e2e/fake-anthropic/server.ts`), which answers with a
// scripted legal play and a one-line comment, so nothing here costs money and no production
// code path knows about the fake. A guest finds Claude in the picker, plays it, reads its
// comments in the Commentary panel, and the server records each call's usage (the operator
// reads it with `backgammon-bots llm status`). The match is replayed afterwards with the
// chart and the same comments. The guards (the kill switch, the budget) change what every
// guest sees, so they are in `operator/claude-guards.spec.ts`, which runs alone.

test.skip(!HAS_FAKE_STACK, NO_FAKE_STACK);

/** What the fake endpoint says with each play. */
const SCRIPTED = /Fake Claude plays .+, as scripted\./;

test("Claude is in the picker, after the ladder, and a match against it shows its comments", async ({
  page,
}) => {
  const bots = await listBots(page);
  const claude = await availableBot(page, CLAUDE_HAIKU);
  expect(claude.commentary, "the catalogue says Claude comments").toBe("comment");

  // The picker lists the server's catalogue in its order: the ladder, then the Claude bots.
  await page.goto("/play");
  const radios = page.getByRole("group", { name: "Opponent" }).getByRole("radio");
  await expect(radios).toHaveCount(bots.length + 1);
  expect(bots.map((bot) => bot.id).slice(-3)).toEqual([
    "bot-claude-haiku-5-5",
    "bot-claude-sonnet-5-5",
    "bot-claude-opus-5-5",
  ]);
  await expect(
    page.getByRole("radio", { name: claude.display_name, exact: true }),
  ).toBeEnabled();
  expect(await axeViolations(page)).toEqual([]);

  const room = await startAgainstBot(page, claude.display_name);
  await expect(room.title).toHaveText(
    new RegExp(
      `^1-point match: Guest [0-9A-F]{4} \\(White\\) against ${claude.display_name} \\(Black\\)$`,
    ),
  );

  // A bot that comments opens the match on the Commentary tab (BG-69 Q006); the room's
  // helpers read the Moves tab, so the guest plays there and comes back to read.
  await expect(page.getByRole("tab", { name: "Commentary" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await page.getByRole("tab", { name: "Moves" }).click();
  await room.playATurn();
  await room.untilRollIsOffered();
  await room.playATurn();
  await room.untilRollIsOffered();
  await page.getByRole("tab", { name: "Commentary" }).click();

  const lines = page.getByRole("list", { name: "Commentary" }).getByRole("listitem");
  await expect(lines.first()).toContainText(`${claude.display_name} (Black)`);
  await expect(lines.first()).toContainText("Comment");
  await expect(lines.first()).toContainText(SCRIPTED);
  expect(await lines.count()).toBeGreaterThanOrEqual(2);
  const announcement = page.getByRole("status", { name: "Commentary announcements" });
  await expect(announcement).toContainText(`${claude.display_name}, comment:`);
  expect(await axeViolations(page)).toEqual([]);

  // Each call left a usage row: the operator's status counts the model's calls, and the
  // fake endpoint answered them (the SDK's own base URL points at it).
  await expect
    .poll(async () => (await llmStatus()).calls[claude.id.replace("bot-", "")] ?? 0, {
      timeout: 20_000,
    })
    .toBeGreaterThanOrEqual(2);
  expect(await fakeAnthropic.calls()).toBeGreaterThanOrEqual(2);

  // The match ends, and its replay shows the chart and the comments in step with the events.
  await room.resign("single game");
  await expect(room.matchResult).toHaveText("Black won the match, 1 to 0.");
  await page.getByRole("link", { name: "Replay this match" }).click();
  await expect(
    page.getByRole("heading", { level: 2, name: "Win probability" }),
  ).toBeVisible();
  await expect(
    page.getByRole("img", { name: /chance to win starts at \d+%/ }),
  ).toBeVisible();
  const events = page.getByRole("list", { name: "Events" });
  const marked = events.getByRole("button", { name: /, with commentary$/ });
  await expect(marked.first()).toBeVisible();
  await marked.first().click();
  const section = page.getByRole("region", { name: "Commentary" });
  await expect(
    section.getByRole("list", { name: "Said with this event" }),
  ).toContainText(SCRIPTED);
  await expect(
    section.getByRole("list", { name: "Said with this event" }),
  ).toContainText(claude.display_name);
  expect(await axeViolations(page)).toEqual([]);
});
