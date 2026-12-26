import { expect, type Page, test } from "@playwright/test";

import { axeViolations } from "../support/axe";
import { listBots, type ListedBot } from "../support/bots";
import { GameRoom } from "../support/game-room";

// The bot picker (BG-68): the new-game page lists the server's catalogue, a guest picks a
// bot by its name and plays it, the choice is remembered in the browser, and hot-seat
// stays usable when the list cannot load. The names and the order are the API's, read
// from `GET /api/v1/bots`, never copied here; only the bot to play, TD 0-ply, is named
// (the ladder's own id), and Claude is not: its entries appear only on a server with a key
// and a budget, which this suite does not assume. The dice are the server's.

async function catalogue(page: Page): Promise<readonly ListedBot[]> {
  return listBots(page);
}

/** The display name of a bot the test needs, or a failure that says which is missing. */
function nameOf(bot: ListedBot | undefined, what: string): string {
  if (bot === undefined) {
    throw new Error(`The catalogue has no ${what}.`);
  }
  return bot.display_name;
}

const HOT_SEAT = "Two players on this device (hot-seat)";

test("the new-game page lists the bots in the server's order, then hot-seat", async ({
  page,
}) => {
  const bots = await catalogue(page);
  await page.goto("/play");
  const group = page.getByRole("group", { name: "Opponent" });

  const radios = group.getByRole("radio");
  await expect(radios).toHaveCount(bots.length + 1);
  for (const [index, bot] of bots.entries()) {
    await expect(radios.nth(index)).toHaveAccessibleName(bot.display_name);
  }
  await expect(radios.nth(bots.length)).toHaveAccessibleName(HOT_SEAT);
  // The first available bot is chosen until the guest chooses; a ladder bot has no levels.
  const first = nameOf(
    bots.find((bot) => bot.available),
    "available bot",
  );
  await expect(group.getByRole("radio", { name: first, exact: true })).toBeChecked();
  await expect(page.getByRole("group", { name: "Difficulty" })).toHaveCount(0);
});

test("a guest picks TD 0-ply, plays it, and finds it chosen again", async ({
  page,
}) => {
  const bots = await catalogue(page);
  const td = bots.find((bot) => bot.id === "bot-td-0ply");
  expect(td?.available, "the server's champion is loaded").toBe(true);
  const name = nameOf(td, "TD 0-ply bot");

  await page.goto("/play");
  await page.getByRole("radio", { name, exact: true }).check();
  await page.getByRole("spinbutton", { name: "Points to win" }).fill("1");
  await page.getByRole("button", { name: "Start the game" }).click();

  const room = new GameRoom(page);
  await expect(room.title).toHaveText(
    new RegExp(
      `^1-point match: Guest [0-9A-F]{4} \\(White\\) against ${name} \\(Black\\)$`,
    ),
  );
  await room.playATurn();
  await room.untilRollIsOffered();
  await expect(
    room.moves.filter({ hasText: /^Black (played|cannot move)/ }).first(),
  ).toBeVisible();

  // The last game's choice is what the next visit starts from, and a reload keeps it.
  await page.goto("/play");
  await expect(page.getByRole("radio", { name, exact: true })).toBeChecked();
  await expect(page.getByRole("spinbutton", { name: "Points to win" })).toHaveValue(
    "1",
  );
  await page.reload();
  await expect(page.getByRole("radio", { name, exact: true })).toBeChecked();
});

test("the opponent can be chosen with the keyboard alone", async ({ page }) => {
  const bots = await catalogue(page);
  await page.goto("/play");
  const [first, second] = bots.filter((bot) => bot.available);
  const [from, to] = [nameOf(first, "first bot"), nameOf(second, "second bot")];

  await page.getByRole("radio", { name: from, exact: true }).focus();
  await page.keyboard.press("ArrowDown");

  const next = page.getByRole("radio", { name: to, exact: true });
  await expect(next).toBeChecked();
  await expect(next).toBeFocused();
});

test("hot-seat stays usable when the list of bots cannot load", async ({ page }) => {
  await page.route("**/api/v1/bots", (route) => route.abort());
  await page.goto("/play");

  await expect(page.getByRole("alert")).toContainText(
    "The list of opponents could not be loaded.",
  );
  await expect(page.getByRole("button", { name: "Start the game" })).toBeDisabled();
  expect(await axeViolations(page)).toEqual([]);

  await page.getByRole("radio", { name: HOT_SEAT }).check();
  await page.getByRole("spinbutton", { name: "Points to win" }).fill("1");
  await page.getByRole("button", { name: "Start the game" }).click();
  await expect(new GameRoom(page).title).toHaveText("1-point match, in hot-seat");
});

test("Try again loads the list once the server answers", async ({ page }) => {
  await page.route("**/api/v1/bots", (route) => route.abort());
  await page.goto("/play");
  await expect(page.getByRole("alert")).toBeVisible();

  await page.unroute("**/api/v1/bots");
  await page.getByRole("button", { name: "Try again" }).click();

  await expect(page.getByRole("group", { name: "Opponent" })).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Start the game" })).toBeEnabled();
});

/** The ladder of built-in bots, weakest rung first (BG-63): the picker's order, then Claude's. */
const LADDER = [
  "bot-random",
  "bot-heuristic",
  "bot-pubeval",
  "bot-heuristic-1ply",
  "bot-td-0ply",
  "bot-td-1ply",
  "bot-td-2ply",
] as const;

test("the picker shows the ladder in its order, each bot with its rating as text", async ({
  page,
}) => {
  const bots = await catalogue(page);

  // The catalogue climbs the ladder rung by rung, from 1, and holds the ladder's bots first
  // (Claude's bots come after them, on a server with a key and a budget).
  expect(bots.map((bot) => bot.rung)).toEqual(bots.map((_, index) => index + 1));
  expect(bots.slice(0, LADDER.length).map((bot) => bot.id)).toEqual([...LADDER]);

  // The picker lists them in that order, and says each rated bot's rating in words.
  await page.goto("/play");
  const radios = page.getByRole("group", { name: "Opponent" }).getByRole("radio");
  for (const [index, bot] of bots.entries()) {
    await expect(radios.nth(index)).toHaveAccessibleName(bot.display_name);
    if (bot.rating !== null) {
      await expect(radios.nth(index).locator("xpath=ancestor::label")).toContainText(
        `Rating ${String(Math.round(bot.rating.fibs_rating))} (won ${String(bot.rating.matches_won)} of ${String(bot.rating.matches_played)} rated matches).`,
      );
    }
  }
  // The ladder climbs: the first rung is the weakest bot and the TD network the strongest
  // that was rated (the ratings are not a strict order of the rungs in between).
  const rating = (id: string) => bots.find((bot) => bot.id === id)?.rating?.fibs_rating;
  expect(rating("bot-random")).toBeLessThan(rating("bot-heuristic") ?? 0);
  expect(rating("bot-heuristic")).toBeLessThan(rating("bot-td-1ply") ?? 0);
});
