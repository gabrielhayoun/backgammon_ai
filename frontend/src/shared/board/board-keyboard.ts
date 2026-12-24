import type { FocusMove } from "../../domain/board";

const FOCUS_MOVE_BY_KEY: ReadonlyMap<string, FocusMove> = new Map([
  ["ArrowLeft", "left"],
  ["ArrowRight", "right"],
  ["ArrowUp", "up"],
  ["ArrowDown", "down"],
  ["Home", "rowStart"],
  ["End", "rowEnd"],
]);

/** How to move around the board from the keyboard, read out when the board is entered. */
export const BOARD_KEYBOARD_HINT =
  "Arrow keys move between the points, the bar and the trays; Home and End go to the ends of a row.";

/** How to move checkers from the keyboard, added to the hint when the board takes input. */
export const BOARD_INPUT_HINT =
  "Enter or Space picks up a checker or puts it down; Escape puts it back.";

/**
 * Finds the focus move a key asks for on the board's overlay.
 *
 * @param key - A `KeyboardEvent.key`, such as `ArrowLeft`.
 * @returns The move, or `undefined` for a key the board leaves to the browser.
 */
export function focusMoveOfKey(key: string): FocusMove | undefined {
  return FOCUS_MOVE_BY_KEY.get(key);
}
