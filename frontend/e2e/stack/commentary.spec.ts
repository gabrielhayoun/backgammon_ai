import { expect, type Page, test } from "@playwright/test";

import { axeViolations } from "../support/axe";
import { GameRoom, startGame } from "../support/game-room";

// What a bot says about its plays (BG-69): a guest plays the TD network, which analyses
// each play in a fixed template, and reads it in the Commentary tab beside the moves, in
// the live region and, afterwards, in the replay, whose list marks the events that have
// some; a guest plays Random, which says nothing, and the tab says so; hot-seat has no
// tab. The bots' names come from `GET /api/v1/bots`, never copied here, and so does the
// rule that tells which bot comments (its `commentary` field): the specs read it from the
// catalogue too. No model is called: Claude's case is the component tests' (fake frames).
// The dice are the server's, so the specs play whatever the page offers.
// `E2E_SCREENSHOT_DIR` saves a screenshot of the pages for the owner's manual check.

interface ListedBot {
  readonly id: string;
  readonly display_name: string;
  readonly available: boolean;
  readonly commentary: "none" | "comment" | "analysis";
}

async function bot(page: Page, id: string): Promise<ListedBot> {
  const response = await page.request.get("/api/v1/bots");
  expect(response.ok()).toBe(true);
  const body = (await response.json()) as { readonly bots: readonly ListedBot[] };
  const found = body.bots.find((candidate) => candidate.id === id);
  if (found?.available !== true) {
    throw new Error(`The catalogue offers no ${id} to play.`);
  }
  return found;
}

async function screenshot(page: Page, name: string): Promise<void> {
  const folder = process.env.E2E_SCREENSHOT_DIR;
  if (folder !== undefined && folder !== "") {
    await page.screenshot({ path: `${folder}/${name}.png`, fullPage: true });
  }
}

/** How far the page is wider than the window, in pixels: 0 or less when it fits. */
function sidewaysOverflow(page: Page): Promise<number> {
  return page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
}

/** Starts a 1-point match against a bot of the ladder, picked by its name. */
async function startAgainst(page: Page, name: string): Promise<GameRoom> {
  await page.goto("/play");
  await page.getByRole("radio", { name, exact: true }).check();
  await page.getByRole("spinbutton", { name: "Points to win" }).fill("1");
  await page.getByRole("button", { name: "Start the game" }).click();
  const room = new GameRoom(page);
  await expect(room.title).toBeVisible();
  return room;
}

const ANALYSIS = /wins \d+%, gammon \d+%/;

test("a guest plays TD 0-ply and reads its analysis of each play, then in the replay", async ({
  page,
}) => {
  const td = await bot(page, "bot-td-0ply");
  expect(td.commentary, "the catalogue says the network analyses").toBe("analysis");
  const room = await startAgainst(page, td.display_name);
  await room.playATurn();
  await room.untilRollIsOffered();
  await room.playATurn();
  await room.untilRollIsOffered();

  // The moves stay first against a bot that does not comment in words (Claude's does).
  await expect(page.getByRole("tab", { name: "Moves" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await page.getByRole("tab", { name: "Commentary" }).click();
  const lines = page.getByRole("list", { name: "Commentary" }).getByRole("listitem");
  await expect(lines.first()).toContainText(`${td.display_name} (Black)`);
  await expect(lines.first()).toContainText("Analysis");
  await expect(lines.first()).toContainText(ANALYSIS);
  expect(await lines.count()).toBeGreaterThanOrEqual(1);

  // The live region said it, politely, the first time at once.
  const announcement = page.getByRole("status", { name: "Commentary announcements" });
  await expect(announcement).toHaveAttribute("aria-live", "polite");
  await expect(announcement).toContainText(`${td.display_name}, analysis:`);

  // More plays, more lines, in order: the room's helpers read the Moves tab, so the
  // guest goes back to it to play, and the lines kept coming meanwhile.
  // A bot says a line with each play it makes, and none when its roll allows no move, so a
  // turn may add nothing: the guest plays on, a few turns at most.
  const before = await lines.count();
  for (let turn = 0; turn < 4 && (await lines.count()) <= before; turn += 1) {
    await page.getByRole("tab", { name: "Moves" }).click();
    await room.playATurn();
    await room.untilRollIsOffered();
    await page.getByRole("tab", { name: "Commentary" }).click();
    await expect
      .poll(() => lines.count(), { timeout: 3_000 })
      .toBeGreaterThan(before)
      .catch(() => undefined);
  }
  expect(await lines.count()).toBeGreaterThan(before);

  // The page fits a phone, and axe finds nothing.
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0);
  await screenshot(page, "bg69-room");
  expect(await axeViolations(page)).toEqual([]);
  await page.setViewportSize({ width: 1280, height: 900 });

  // The replay marks the events that have commentary, and shows them with the scrubber.
  await page.getByRole("link", { name: "Replay this match" }).click();
  const events = page.getByRole("list", { name: "Events" });
  const marked = events.getByRole("button", { name: /, with commentary$/ });
  await expect(marked.first()).toBeVisible();
  await marked.first().click();
  const section = page.getByRole("region", { name: "Commentary" });
  await expect(
    section.getByRole("list", { name: "Said with this event" }),
  ).toContainText(ANALYSIS);
  await events.getByRole("button", { name: /^1\./ }).click();
  await expect(section).toContainText("Nothing was said with this event.");
  await marked.first().click();
  await screenshot(page, "bg69-replay");
  expect(await axeViolations(page)).toEqual([]);
});

test("a guest plays Random, and the Commentary tab says that it does not comment", async ({
  page,
}) => {
  const random = await bot(page, "bot-random");
  expect(random.commentary, "the catalogue says Random says nothing").toBe("none");
  const room = await startGame(page);
  await room.playATurn();
  await room.untilRollIsOffered();

  await page.getByRole("tab", { name: "Commentary" }).click();

  await expect(
    page.getByText(`${random.display_name} does not comment on its plays.`),
  ).toBeVisible();
  await expect(page.getByRole("list", { name: "Commentary" })).toHaveCount(0);
  expect(await axeViolations(page)).toEqual([]);

  await page.getByRole("link", { name: "Replay this match" }).click();
  await expect(
    page
      .getByRole("region", { name: "Commentary" })
      .getByText(`${random.display_name} does not comment on its plays.`),
  ).toBeVisible();
  await expect(
    page.getByRole("list", { name: "Events" }).getByRole("button", {
      name: /with commentary/,
    }),
  ).toHaveCount(0);
});

test("hot-seat has no Commentary tab", async ({ page }) => {
  const room = await startGame(page, { opponent: "hot-seat" });
  await expect(room.title).toBeVisible();

  await expect(page.getByRole("tab", { name: "Moves" })).toBeVisible();
  await expect(page.getByRole("tab", { name: "Commentary" })).toHaveCount(0);
});
