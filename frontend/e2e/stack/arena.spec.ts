import { expect, type Page, test } from "@playwright/test";

import { axeViolations } from "../support/axe";
import { startGame } from "../support/game-room";
import { matchIdOf } from "../support/matches";
import { sendCommandsByHand } from "../support/watch-socket";

// The arena and the leaderboard (BG-71): a guest picks two bots, watches them play live
// with nothing to press, finds the match on the arena's list, a second guest watches the
// same match, a game that someone plays cannot be watched, and the leaderboard sorts by
// keyboard. The bots are the ladder's own (TD 0-ply against Random, both built in: no
// model is called and nothing is spent), and their names come from `GET /api/v1/bots`,
// never copied here. The dice are the server's, and so is the pace (1.5 s a decision by
// default, `BG_ARENA_PACE`): the specs wait for a few moves, never for the match's end.
// The arena holds `BG_ARENA_MATCHES` exhibitions at once (2 by default), so only the first
// test below starts one, and it does everything that needs a running match; a run of
// several profiles at once needs the server to allow one exhibition per profile
// (`BG_ARENA_MATCHES`, and a short `BG_ARENA_PACE` to make the run quick: BG-72's settings
// of `compose.e2e.yaml`, which the native run copies). `E2E_SCREENSHOT_DIR` saves a screenshot of each page for the
// owner's manual check.

interface ListedBot {
  readonly id: string;
  readonly display_name: string;
  readonly available: boolean;
}

async function catalogue(page: Page): Promise<readonly ListedBot[]> {
  const response = await page.request.get("/api/v1/bots");
  expect(response.ok()).toBe(true);
  const body = (await response.json()) as { readonly bots: readonly ListedBot[] };
  return body.bots;
}

function nameOf(bots: readonly ListedBot[], id: string): string {
  const bot = bots.find((candidate) => candidate.id === id);
  if (bot?.available !== true) {
    throw new Error(`The catalogue offers no ${id} to play.`);
  }
  return bot.display_name;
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

/** Starts TD 0-ply (White) against Random (Black), a 1-point match, from the arena. */
async function startArenaMatch(page: Page): Promise<{ td: string; random: string }> {
  const bots = await catalogue(page);
  const td = nameOf(bots, "bot-td-0ply");
  const random = nameOf(bots, "bot-random");
  await page.goto("/arena");
  await page
    .getByRole("group", { name: "White" })
    .getByRole("radio", { name: td, exact: true })
    .check();
  await page
    .getByRole("group", { name: "Black" })
    .getByRole("radio", { name: random, exact: true })
    .check();
  await page.getByRole("spinbutton", { name: "Points to win" }).fill("1");
  await page.getByRole("button", { name: "Start the match" }).click();
  await expect(page).toHaveURL(/\/arena\/[^/]+$/);
  return { td, random };
}

test("a guest starts two bots from the arena and watches them play, with nothing to press", async ({
  page,
  browser,
}) => {
  await page.goto("/arena");
  await expect(
    page.getByRole("heading", { level: 1, name: "The arena" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Start the match" })).toBeEnabled();
  await screenshot(page, "bg71-arena");

  const { td, random } = await startArenaMatch(page);
  const watchPath = new URL(page.url()).pathname;

  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    `1-point match: ${td} (White) against ${random} (Black)`,
  );
  await expect(page.getByText("You are watching this match")).toBeVisible();
  await expect(page.getByRole("status", { name: "Connection" })).toContainText(
    "Connected",
  );
  // Moves arrive by themselves, in order, in the list and in the live region.
  const moves = page.getByRole("tabpanel", { name: "Moves" }).getByRole("listitem");
  await expect(moves.nth(3)).toBeVisible({ timeout: 45_000 });
  await expect(page.getByRole("status", { name: "Last move" })).not.toHaveText(
    "Moves appear here as they are played.",
  );
  await expect(page.getByRole("group", { name: "Backgammon board" })).toBeVisible();
  // A watcher owes nothing and can do nothing: no decision, no action bar.
  await expect(page.getByRole("region", { name: "Your decision" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Roll the dice" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /^Resign/ })).toHaveCount(0);
  await page.keyboard.press("r");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("region", { name: "Your decision" })).toHaveCount(0);
  await screenshot(page, "bg71-watch");
  expect(await axeViolations(page)).toEqual([]);

  // The match is on the arena's list, and its link leads back to the watch view.
  await page.getByRole("link", { name: "The arena" }).click();
  const live = page.getByRole("list", { name: "Playing now" });
  await expect(live).toContainText(`${td} as White against ${random} as Black`);
  expect(await axeViolations(page)).toEqual([]);
  // Other guests' matches may be on the list too: this one's link is the one that leads
  // to this address.
  await live
    .getByRole("link", { name: /^Watch the 1-point match/ })
    .and(page.locator(`[href="${watchPath}"]`))
    .click();
  await expect(page).toHaveURL(/\/arena\/[^/]+$/);
  await expect(page.getByText("You are watching this match")).toBeVisible();

  // A second guest, in another browser, watches the same match and sees it move too.
  const other = await browser.newContext();
  try {
    const watcher = await other.newPage();
    await watcher.goto(page.url());
    await expect(watcher.getByText("You are watching this match")).toBeVisible();
    const seen = watcher.getByRole("tabpanel", { name: "Moves" }).getByRole("listitem");
    await expect(seen.nth(1)).toBeVisible({ timeout: 45_000 });
    await expect(watcher.getByRole("button", { name: "Roll the dice" })).toHaveCount(0);

    // And a command sent by hand, over the watcher's own socket, is refused: a watcher holds
    // no seat (BG-67; BG-72). The match goes on as it was.
    const answers = await sendCommandsByHand(watcher, matchIdOf(watcher), [
      "roll",
      "submit_play",
      "offer_resign",
    ]);
    expect(answers.map((answer) => [answer.type, answer.code])).toEqual([
      ["error", "FORBIDDEN"],
      ["error", "FORBIDDEN"],
      ["error", "FORBIDDEN"],
    ]);
    await expect(watcher.getByText("You are watching this match")).toBeVisible();
  } finally {
    await other.close();
  }

  // On a 390 px phone the watch view fits: the page itself does not scroll sideways.
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("group", { name: "Backgammon board" })).toBeVisible();
  await screenshot(page, "bg71-watch-phone");
  expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0);
});

test("a game someone plays cannot be watched by another guest, who is told so plainly", async ({
  page,
  browser,
}) => {
  await startGame(page, { points: 1 });
  const gameUrl = page.url();

  const other = await browser.newContext();
  try {
    const stranger = await other.newPage();
    await stranger.goto(gameUrl.replace("/matches/", "/arena/"));
    await expect(
      stranger.getByRole("heading", { level: 1, name: "This match cannot be watched" }),
    ).toBeVisible();
    await expect(
      stranger.getByRole("link", { name: "Back to the arena" }),
    ).toBeVisible();
    await expect(stranger.getByRole("button", { name: "Try again" })).toHaveCount(0);
  } finally {
    await other.close();
  }
});

test("the guest's own match opens its game room from the arena's address", async ({
  page,
}) => {
  const room = await startGame(page, { points: 1 });
  await expect(room.title).toBeVisible();
  const roomUrl = page.url();

  await page.goto(roomUrl.replace("/matches/", "/arena/"));

  await expect(page).toHaveURL(roomUrl);
  await expect(room.title).toBeVisible();
});

test("the leaderboard ranks the bots, sorts by keyboard and has no axe violations", async ({
  page,
}) => {
  const bots = await catalogue(page);
  await page.goto("/leaderboard");

  await expect(
    page.getByRole("heading", { level: 1, name: "Leaderboard" }),
  ).toBeVisible();
  const table = page.getByRole("table");
  await expect(table).toBeVisible();
  const rows = table.getByRole("row");
  await expect(rows).toHaveCount(bots.length + 1);
  await screenshot(page, "bg71-leaderboard");
  expect(await axeViolations(page)).toEqual([]);

  // Sorted by rating, best first, until a header says otherwise.
  const rating = page.getByRole("columnheader", { name: /^Rating/ });
  await expect(rating).toHaveAttribute("aria-sort", "descending");

  // The name column, by keyboard alone: A to Z, then flipped.
  const byName = page.getByRole("button", { name: /^Bot/ });
  await byName.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("columnheader", { name: /^Bot/ })).toHaveAttribute(
    "aria-sort",
    "ascending",
  );
  const names = await table.getByRole("rowheader").allTextContents();
  expect(names).toEqual([...names].sort((a, b) => a.localeCompare(b, "en")));
  await page.keyboard.press("Space");
  await expect(page.getByRole("columnheader", { name: /^Bot/ })).toHaveAttribute(
    "aria-sort",
    "descending",
  );
  await expect(page.getByRole("status").filter({ hasText: "Sorted by" })).toHaveText(
    "Sorted by Bot, Z to A.",
  );
});

test("the leaderboard fits a 390 px phone without sideways scrolling of the page", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/leaderboard");
  await expect(page.getByRole("table")).toBeVisible();
  await screenshot(page, "bg71-leaderboard-phone");
  expect(await axeViolations(page)).toEqual([]);
  expect(await sidewaysOverflow(page)).toBeLessThanOrEqual(0);

  // The table scrolls inside its own labelled region, which the keyboard can reach.
  const region = page.getByRole("region", { name: "The bots, ranked by rating" });
  await region.focus();
  await expect(region).toBeFocused();
});

test("the navigation reaches the arena and the leaderboard from the play page", async ({
  page,
}) => {
  await page.goto("/play");
  const nav = page.getByRole("navigation", { name: "Main" });

  await nav.getByRole("link", { name: "Arena" }).click();
  await expect(
    page.getByRole("heading", { level: 1, name: "The arena" }),
  ).toBeVisible();
  await nav.getByRole("link", { name: "Leaderboard" }).click();
  await expect(
    page.getByRole("heading", { level: 1, name: "Leaderboard" }),
  ).toBeVisible();
});
