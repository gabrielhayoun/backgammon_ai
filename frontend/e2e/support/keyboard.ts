import { expect, type Locator, type Page } from "@playwright/test";

import type { GameRoom } from "./game-room";

// Playing with the keyboard alone (BG-30): no pointer, no `locator.focus()`, no click.
// The page is walked as a person walks it: Tab between the controls, the arrow keys over
// the board, Enter to pick up a checker and put it down, and the room's shortcuts (R to
// roll, C to confirm, U to undo). What the focus is on is read from its accessible name,
// which is what a screen reader would say.

/** The most Tab presses before the focus must have reached what it was sent to. */
const MOST_TABS = 40;

/**
 * The key that moves the focus to the next control. WebKit on macOS, like Safari, skips
 * buttons and checkboxes with Tab unless "Press Tab to highlight each item" is on; its
 * Option-Tab reaches every control. On Linux, where the suite runs in CI and in the
 * image, Tab does.
 */
const NEXT_CONTROL = process.platform === "darwin" ? "Alt+Tab" : "Tab";

function nextControl(page: Page): Promise<void> {
  const isWebKit = page.context().browser()?.browserType().name() === "webkit";
  return page.keyboard.press(isWebKit ? NEXT_CONTROL : "Tab");
}

/** The targets in a row of the board: 12 points, the bar and two trays, at most. */
const MOST_TARGETS_IN_A_ROW = 16;

/** The most steps of a turn: four moves of a double, each perhaps with a choice. */
const MOST_STEPS_IN_A_TURN = 12;

/** The accessible name of the element that has the focus, or an empty text. */
export async function focusedName(page: Page): Promise<string> {
  return page.evaluate(() => {
    const element = document.activeElement;
    if (element === null) {
      return "";
    }
    return (element.getAttribute("aria-label") ?? element.textContent).trim();
  });
}

/**
 * Presses Tab until the focus is on an element, and fails if it never gets there.
 *
 * @param page - The page.
 * @param target - What the focus must reach.
 */
export async function tabTo(page: Page, target: Locator): Promise<void> {
  for (let tabs = 0; tabs < MOST_TABS; tabs += 1) {
    if (await target.evaluate((element) => element === document.activeElement)) {
      return;
    }
    await nextControl(page);
  }
  await expect(target).toBeFocused();
}

async function focusIsOnTheBoard(page: Page): Promise<boolean> {
  return page.evaluate(
    () =>
      document.activeElement?.closest(
        '[role="group"][aria-label="Backgammon board"]',
      ) !== null,
  );
}

/**
 * Moves the focus over the board with the keys a person uses (Tab into the board, then
 * the arrow keys, Home and the other row) until it is on a target whose name matches.
 *
 * @param page - The page.
 * @param name - The name to find, such as `/, can move/`.
 */
export async function focusBoardTarget(page: Page, name: RegExp): Promise<void> {
  for (let tabs = 0; tabs < MOST_TABS && !(await focusIsOnTheBoard(page)); tabs += 1) {
    await nextControl(page);
  }
  for (const row of ["ArrowUp", "ArrowDown"]) {
    await page.keyboard.press(row);
    await page.keyboard.press("Home");
    for (let target = 0; target < MOST_TARGETS_IN_A_ROW; target += 1) {
      if (name.test(await focusedName(page))) {
        return;
      }
      await page.keyboard.press("ArrowRight");
    }
  }
  throw new Error(`The keyboard found no target of the board named ${String(name)}.`);
}

/**
 * Picks up the first checker that can move, with the keyboard, and puts it down on the
 * first place the board highlights.
 *
 * @param page - The page, with a play pending.
 */
export async function moveACheckerByKeyboard(page: Page): Promise<void> {
  await focusBoardTarget(page, /, can move/);
  await page.keyboard.press("Enter");
  await focusBoardTarget(page, /, highlighted$/);
  await page.keyboard.press("Enter");
}

/** The most rolls in a row that can leave no move to make (see `GameRoom`). */
const MOST_ROLLS_FOR_A_PLAY = 12;

/**
 * Presses R, and waits for what the roll led to.
 *
 * @param room - The room of a page whose focus is not in a text field, with Roll offered.
 * @returns `true` when a play is pending, `false` when the roll allowed no move and the
 *   turn passed.
 */
async function rollByKeyboard(room: GameRoom): Promise<boolean> {
  const passesBefore = await room.passes.count();
  const rollsBefore = await room.rolls.count();
  await room.page.keyboard.press("r");
  await expect.poll(() => room.rolls.count()).toBeGreaterThan(rollsBefore);
  await expect(room.nextStepOfThePlay.or(room.passes.nth(passesBefore))).toBeVisible();
  return (await room.passes.count()) === passesBefore;
}

/**
 * Rolls with R until a play is pending (a roll that allows no move passes the turn, so
 * it rolls again after the bot's reply), and does nothing when the opening roll has
 * left a play to make already.
 *
 * @param room - The room of a page whose focus is not in a text field.
 */
export async function rollForAPlayByKeyboard(room: GameRoom): Promise<void> {
  for (let roll = 0; roll < MOST_ROLLS_FOR_A_PLAY; roll += 1) {
    await room.takeADoubleIfOffered();
    if (!(await room.roll.isVisible()) || (await rollByKeyboard(room))) {
      return;
    }
  }
  throw new Error(`No roll in ${String(MOST_ROLLS_FOR_A_PLAY)} left a move to make.`);
}

/**
 * Plays one whole turn with the keyboard: R rolls (unless the dice are rolled already),
 * checkers move by Enter on the board, a choice of routes is answered by Enter on its
 * first button, and C confirms.
 *
 * @param room - The room of a page whose focus is not in a text field.
 */
export async function playATurnByKeyboard(room: GameRoom): Promise<void> {
  const { page } = room;
  await room.takeADoubleIfOffered();
  if ((await room.roll.isVisible()) && !(await rollByKeyboard(room))) {
    // The roll allowed no move: the turn passed, and there is nothing to play.
    return;
  }
  for (let step = 0; step < MOST_STEPS_IN_A_TURN; step += 1) {
    await expect(room.nextStepOfThePlay).toBeVisible();
    if (await room.confirm.isVisible()) {
      break;
    }
    if (await room.routeChoice.isVisible()) {
      // The first route takes the focus when the choice opens.
      await page.keyboard.press("Enter");
    } else {
      await moveACheckerByKeyboard(page);
    }
  }
  await page.keyboard.press("c");
  await expect(room.confirmShown).toBeHidden();
}
