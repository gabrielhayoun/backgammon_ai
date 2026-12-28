import { expect, type Locator, type Page, test } from "@playwright/test";

import { GameRoom } from "../support/game-room";
import {
  focusBoardTarget,
  moveACheckerByKeyboard,
  playATurnByKeyboard,
  rollForAPlayByKeyboard,
  tabTo,
} from "../support/keyboard";

// A keyboard-only turn (BG-30, FR-402): from the play page to the bot's reply, without
// the pointer. Tab reaches Start, Enter starts the game, R rolls, the arrow keys walk the
// board, Enter picks up a checker and puts it down, Escape and U take a move back, and C
// confirms. Which checker moves is whatever the roll allows: the test reads the names
// the board gives its targets (`, can move`, `, highlighted`).
//
// BG-77 extends it to the two other places a person chooses before the board: the bot
// picker of the play page, and the arena's, which ends on the watch page, where a
// guest who only watches still reaches every control (UAT-11).

/**
 * More than the catalogue lists: the most arrow presses that cross its radio group. The
 * catalogue grew past the first 12 with the TD variants (BG-88) and the Claude and ChatGPT
 * models, which BG-81's acceptance run found: the keys stop as soon as the bot is checked.
 */
const MOST_BOTS = 40;

interface ListedBot {
  readonly id: string;
  readonly display_name: string;
  readonly available: boolean;
}

/** The name the catalogue gives a bot of the ladder, which every server has. */
async function botName(page: Page, id: string): Promise<string> {
  const response = await page.request.get("/api/v1/bots");
  expect(response.ok()).toBe(true);
  const body = (await response.json()) as { readonly bots: readonly ListedBot[] };
  const bot = body.bots.find((candidate) => candidate.id === id);
  if (bot?.available !== true) {
    throw new Error(`The catalogue offers no ${id} to play.`);
  }
  return bot.display_name;
}

/**
 * Chooses a bot of a group of radio buttons the way a keyboard does: Tab to the group's
 * checked radio (the group is one stop), then the arrow keys, which move the choice. The
 * engines differ at the end of the list (Chromium wraps round to the first radio, WebKit
 * stops), so the keys go down first and then up, which finds the bot in every engine.
 */
async function chooseByArrows(group: Locator, name: string): Promise<void> {
  const page = group.page();
  const wanted = group.getByRole("radio", { name, exact: true });
  await tabTo(page, group.getByRole("radio", { checked: true }));
  for (const key of ["ArrowDown", "ArrowUp"]) {
    for (
      let presses = 0;
      presses < MOST_BOTS && !(await wanted.isChecked());
      presses += 1
    ) {
      await page.keyboard.press(key);
    }
  }
  await expect(wanted).toBeChecked();
  await expect(wanted).toBeFocused();
}

/** Sets the number of points with the keys: Tab to the field, replace what it holds. */
async function typePoints(page: Page, points: string): Promise<void> {
  const field = page.getByRole("spinbutton", { name: "Points to win" });
  await tabTo(page, field);
  await page.keyboard.press("ControlOrMeta+A");
  await page.keyboard.type(points);
  await expect(field).toHaveValue(points);
}

test("a turn is played with the keyboard alone, and the bot answers it", async ({
  page,
}) => {
  await page.goto("/play");
  await tabTo(page, page.getByRole("button", { name: "Start the game" }));
  await page.keyboard.press("Enter");
  const room = new GameRoom(page);
  await expect(room.title).toBeVisible();
  await room.untilPlayable();

  await playATurnByKeyboard(room);

  // The bot replies, and the keyboard player is asked again.
  await room.untilRollIsOffered();
  await expect(
    room.moves.filter({ hasText: /^White (played|cannot move)/ }),
  ).toHaveCount(1);
  await expect(
    room.moves.filter({ hasText: /^Black (played|cannot move)/ }).first(),
  ).toBeVisible();
});

test("a checker picked up is put back with Escape, and a move is undone with U", async ({
  page,
}) => {
  await page.goto("/play");
  await tabTo(page, page.getByRole("button", { name: "Start the game" }));
  await page.keyboard.press("Enter");
  const room = new GameRoom(page);
  await room.untilPlayable();
  // A roll that allows no move only passes the turn: roll until there is a play.
  await rollForAPlayByKeyboard(room);
  await expect(room.movable.first()).toBeVisible();
  const undo = page.getByRole("button", { name: "Undo" });
  await expect(undo).toBeDisabled();

  // Pick up a checker: its destinations are named, and Escape puts it back.
  await focusBoardTarget(page, /, can move/);
  await page.keyboard.press("Enter");
  await expect(room.destinations.first()).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(room.destinations).toHaveCount(0);

  // Move one checker: Undo wakes, and U takes the move back.
  await moveACheckerByKeyboard(page);
  await expect(undo).toBeEnabled();
  await page.keyboard.press("u");
  await expect(undo).toBeDisabled();
  await expect(room.movable.first()).toBeVisible();
});

test("the bot picker is chosen with the keyboard: arrows pick the bot, Tab reaches the points and Start", async ({
  page,
}) => {
  const td = await botName(page, "bot-td-0ply");
  await page.goto("/play");
  await expect(page.getByRole("button", { name: "Start the game" })).toBeEnabled();

  await chooseByArrows(page.getByRole("group", { name: "Opponent" }), td);
  await typePoints(page, "1");
  await tabTo(page, page.getByRole("button", { name: "Start the game" }));
  await page.keyboard.press("Enter");

  const room = new GameRoom(page);
  await expect(room.title).toHaveText(
    new RegExp(`^1-point match: .* \\(White\\) against ${td} \\(Black\\)$`),
  );
  // The focus is free, not held by the page it left: R rolls the first dice.
  await room.untilPlayable();
  await rollForAPlayByKeyboard(room);
  await expect(room.movable.first()).toBeVisible();
});

test("two bots are chosen in the arena with the keyboard, and the watch page is reached and left with it", async ({
  page,
}) => {
  const td = await botName(page, "bot-td-0ply");
  const random = await botName(page, "bot-random");
  await page.goto("/arena");
  await expect(page.getByRole("button", { name: "Start the match" })).toBeEnabled();

  await chooseByArrows(page.getByRole("group", { name: "White" }), td);
  await chooseByArrows(page.getByRole("group", { name: "Black" }), random);
  await typePoints(page, "1");
  await tabTo(page, page.getByRole("button", { name: "Start the match" }));
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/arena\/[^/]+$/);
  const watchPath = new URL(page.url()).pathname;
  await expect(page.getByText("You are watching this match")).toBeVisible();

  // A watcher has nothing to decide, but every control it has is reached and works:
  // the match's tabs (arrow keys switch them), and the settings under the board.
  const commentary = page.getByRole("tab", { name: "Commentary" });
  await tabTo(page, page.getByRole("tab", { name: "Moves" }));
  await page.keyboard.press("ArrowRight");
  await expect(commentary).toBeFocused();
  await expect(commentary).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("ArrowLeft");
  await expect(page.getByRole("tab", { name: "Moves" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  const settings = page.locator("summary", { hasText: "Settings" });
  await tabTo(page, settings);
  await page.keyboard.press("Enter");
  const speed = page.getByRole("radio", { name: "Fast" });
  await expect(speed).toBeVisible();
  await tabTo(
    page,
    page
      .getByRole("group", { name: "Animation speed" })
      .getByRole("radio", { checked: true }),
  );
  await page.keyboard.press("ArrowDown");
  await expect(
    page
      .getByRole("group", { name: "Animation speed" })
      .getByRole("radio", { checked: true }),
  ).toBeFocused();

  // Back to the arena by its link, and from the list to the same match again.
  const arenaLink = page.getByRole("link", { name: "The arena" }).first();
  await tabTo(page, arenaLink);
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("heading", { level: 1, name: "The arena" }),
  ).toBeVisible();
  const live = page.getByRole("list", { name: "Playing now" });
  const watch = live
    .getByRole("link", { name: /^Watch the 1-point match/ })
    .and(page.locator(`[href="${watchPath}"]`));
  await tabTo(page, watch);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(new RegExp(`${watchPath}$`));
  await expect(page.getByText("You are watching this match")).toBeVisible();
});
