import { expect, type Locator, type Page } from "@playwright/test";

import { type GameRoom, startGame } from "./game-room";

// What the M3 specs (BG-46) need around a finished match: play one to its end, read its
// id, open it from the header's links, and read a board as a person's assistive
// technology does. Like the driver (BG-30), it reads what the page offers and knows no
// rule (ADR-003).

/** A match that is over, and the room it was played in. */
export interface FinishedMatch {
  /** The game room, still open on the match. */
  readonly room: GameRoom;
  /** The match's id, the one of its address. */
  readonly matchId: string;
}

/** How a match is played to its end. */
export interface MatchToPlay {
  /** How many turns the guest plays before it resigns; two by default. */
  readonly turns?: number;
}

/**
 * Plays a match of 1 point against the Random bot to its end: the guest (White) plays a
 * few turns, whose dice nobody knows in advance, and the bot answers each; then the guest
 * resigns the game, which the bot accepts, and the bot wins the match, 1 to 0 (a
 * resignation worth a single game, BG-30 Q007).
 *
 * @param page - A fresh page, whose context is the guest.
 * @param match - How many turns to play first.
 * @returns The room and the match's id.
 */
export async function playAMatchToItsEnd(
  page: Page,
  { turns = 2 }: MatchToPlay = {},
): Promise<FinishedMatch> {
  const room = await startGame(page, { points: 1 });
  for (let turn = 0; turn < turns; turn += 1) {
    await room.playATurn();
  }
  await room.untilRollIsOffered();
  await room.resign("single game");
  await expect(room.matchResult).toHaveText("Black won the match, 1 to 0.");
  return { room, matchId: matchIdOf(page) };
}

/**
 * Reads the id of the match a page shows from its address, `/matches/<id>` or
 * `/matches/<id>/replay`.
 *
 * @param page - A page on a match's room or replay.
 * @returns The match's id.
 */
export function matchIdOf(page: Page): string {
  const id = new URL(page.url()).pathname.split("/")[2];
  if (id === undefined) {
    throw new Error(`${page.url()} is not the address of a match.`);
  }
  return id;
}

/** The links of the header's main navigation. */
export type HeaderLink = "History" | "Settings";

/**
 * Follows a link of the header, as a person does: the app navigates without a reload.
 *
 * @param page - Any page of the app.
 * @param link - Where to go.
 */
export async function openFromHeader(page: Page, link: HeaderLink): Promise<void> {
  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: link })
    .click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    link === "History" ? "Match history" : "Settings",
  );
}

/**
 * Reads a board the way a screen reader does: every checker, die and the cube, by name.
 * The first line of the tree names the board itself, which differs between the game room
 * ("Backgammon board") and the replay ("Replay board"), so it is left out: what is left
 * is the position the page was given.
 *
 * @param board - The board's group.
 * @returns The board's accessible tree, without its own name.
 */
export async function boardAsRead(board: Locator): Promise<string> {
  const tree = await board.ariaSnapshot();
  return tree.replace(/^- group "[^"]*"/, "- group");
}

/**
 * Reads the colour that the board's bed is painted with, as the browser computed it.
 * The board's drawing is decorative (ADR-007), so this is the one place a colour is
 * read from the drawing itself: the bed takes the theme's `board.bed`.
 *
 * @param page - A page that shows a board.
 * @returns The computed fill, such as `rgb(58, 125, 82)`.
 */
export async function boardBedColour(page: Page): Promise<string> {
  return page
    .locator("svg .fill-board-bed")
    .first()
    .evaluate((bed) => getComputedStyle(bed).fill);
}

/**
 * Writes a theme's `#rrggbb` colour the way a browser reports a computed one.
 *
 * @param hex - A colour such as `#3a7d52`.
 * @returns Such as `rgb(58, 125, 82)`.
 */
export function asComputedColour(hex: string): string {
  const [red, green, blue] = [1, 3, 5].map((start) =>
    Number.parseInt(hex.slice(start, start + 2), 16),
  );
  return `rgb(${String(red)}, ${String(green)}, ${String(blue)})`;
}
