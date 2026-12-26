import { expect, type Page } from "@playwright/test";

import { GameRoom } from "./game-room";

// The bot catalogue and the new-game page, as the M5 specs (BG-72) use them: names and
// order come from `GET /api/v1/bots`, never copied into a spec; only the ids of the bots a
// spec needs to play are named (the ladder's own and the Claude bots', whose entries
// appear only on a server with a key and a budget).

/** A bot of the catalogue, with the fields the specs read (the API names them in snake case). */
export interface ListedBot {
  readonly id: string;
  readonly display_name: string;
  readonly rung: number;
  readonly available: boolean;
  readonly commentary: "none" | "comment" | "analysis";
  readonly rating: {
    readonly fibs_rating: number;
    readonly matches_played: number;
    readonly matches_won: number;
    readonly vs_pubeval: {
      readonly points_per_game: number;
      readonly low: number;
      readonly high: number;
    } | null;
  } | null;
}

/** The ids of the bots the specs play. */
export const HEURISTIC = "bot-heuristic";
export const CLAUDE_HAIKU = "bot-claude-haiku-5-5";

/** The catalogue as `GET /api/v1/bots` sends it. */
export interface ListedCatalogue {
  readonly bots: readonly ListedBot[];
  /** The ratings report the ratings come from; `null` when the server has none. */
  readonly ratings_run: { readonly as_of: string; readonly matches: number } | null;
}

/**
 * Reads the whole catalogue as the picker does.
 *
 * @param page - Any page of the app.
 * @returns The bots in the server's order, and the report behind their ratings.
 */
export async function readCatalogue(page: Page): Promise<ListedCatalogue> {
  const response = await page.request.get("/api/v1/bots");
  expect(response.ok()).toBe(true);
  return (await response.json()) as ListedCatalogue;
}

/**
 * Reads the catalogue's bots.
 *
 * @param page - Any page of the app.
 * @returns The bots in the server's order.
 */
export async function listBots(page: Page): Promise<readonly ListedBot[]> {
  return (await readCatalogue(page)).bots;
}

/**
 * Finds a bot the guest can play now, or fails with the bot's id.
 *
 * @param page - Any page of the app.
 * @param id - The bot's id, such as `bot-heuristic`.
 * @returns The bot.
 */
export async function availableBot(page: Page, id: string): Promise<ListedBot> {
  const found = (await listBots(page)).find((candidate) => candidate.id === id);
  if (found?.available !== true) {
    throw new Error(`The catalogue offers no ${id} to play.`);
  }
  return found;
}

/**
 * Waits until the catalogue lists a bot, or no longer does: the server reads the
 * operator's switch within five seconds, so a change reaches the list a little later.
 *
 * @param page - Any page of the app.
 * @param id - The bot's id.
 * @param listed - Whether the bot should be listed.
 */
export async function untilListed(
  page: Page,
  id: string,
  listed: boolean,
): Promise<void> {
  await expect
    .poll(
      async () => (await listBots(page)).some((bot) => bot.id === id && bot.available),
      { timeout: 30_000, intervals: [500, 1000] },
    )
    .toBe(listed);
}

/**
 * Opens the new-game page and starts a 1-point match against a bot picked by its name.
 *
 * @param page - A page of a guest.
 * @param name - The bot's display name, as the picker shows it.
 * @returns The game room that opened.
 */
export async function startAgainstBot(page: Page, name: string): Promise<GameRoom> {
  await page.goto("/play");
  await page.getByRole("radio", { name, exact: true }).check();
  await page.getByRole("spinbutton", { name: "Points to win" }).fill("1");
  await page.getByRole("button", { name: "Start the game" }).click();
  const room = new GameRoom(page);
  await expect(room.title).toBeVisible();
  return room;
}
