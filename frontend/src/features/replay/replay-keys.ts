/**
 * The replay's keys and buttons (BG-45, spec Q011), as data and a pure function (TY703):
 * which command a key press means, and which buttons the controls hold, each with the
 * key that does the same.
 *
 * @packageDocumentation
 */

import type { ReplayCommand } from "../../domain/replay";

/** The parts of a keyboard event that decide what a key means. */
export interface KeyPress {
  readonly key: string;
  readonly shiftKey: boolean;
  readonly ctrlKey: boolean;
  readonly altKey: boolean;
  readonly metaKey: boolean;
}

/**
 * Reads a key press: Left and Right step one event, Shift with them one turn, Page Up
 * and Page Down one game, Home and End jump to the ends. A press with Ctrl, Alt or Meta
 * belongs to the browser (Alt and the arrows are its Back and Forward) and means
 * nothing here.
 *
 * @param press - The key and the modifiers held.
 * @returns The command, or `null` for any other key.
 */
export function commandOfKey(press: KeyPress): ReplayCommand | null {
  if (press.ctrlKey || press.altKey || press.metaKey) {
    return null;
  }
  switch (press.key) {
    case "ArrowLeft":
      return {
        kind: "step",
        unit: press.shiftKey ? "turn" : "event",
        direction: "back",
      };
    case "ArrowRight":
      return {
        kind: "step",
        unit: press.shiftKey ? "turn" : "event",
        direction: "forward",
      };
    case "PageUp":
      return { kind: "step", unit: "game", direction: "back" };
    case "PageDown":
      return { kind: "step", unit: "game", direction: "forward" };
    case "Home":
      return { kind: "start" };
    case "End":
      return { kind: "end" };
    default:
      return null;
  }
}

/** A button of the controls. */
export interface ReplayControl {
  /** The button's name. */
  readonly label: string;
  readonly command: ReplayCommand;
  /** The key that does the same, as `aria-keyshortcuts` writes it. */
  readonly shortcut: string;
}

/** The buttons, from the start to the end. */
export const CONTROLS: readonly ReplayControl[] = Object.freeze([
  { label: "Start", command: { kind: "start" }, shortcut: "Home" },
  {
    label: "Previous game",
    command: { kind: "step", unit: "game", direction: "back" },
    shortcut: "PageUp",
  },
  {
    label: "Previous turn",
    command: { kind: "step", unit: "turn", direction: "back" },
    shortcut: "Shift+ArrowLeft",
  },
  {
    label: "Previous event",
    command: { kind: "step", unit: "event", direction: "back" },
    shortcut: "ArrowLeft",
  },
  {
    label: "Next event",
    command: { kind: "step", unit: "event", direction: "forward" },
    shortcut: "ArrowRight",
  },
  {
    label: "Next turn",
    command: { kind: "step", unit: "turn", direction: "forward" },
    shortcut: "Shift+ArrowRight",
  },
  {
    label: "Next game",
    command: { kind: "step", unit: "game", direction: "forward" },
    shortcut: "PageDown",
  },
  { label: "End", command: { kind: "end" }, shortcut: "End" },
]);

/** The keys in words, for the "Keyboard shortcuts" disclosure. */
export const SHORTCUTS: readonly { readonly keys: string; readonly does: string }[] =
  Object.freeze([
    { keys: "Left, Right", does: "one event back, forward" },
    { keys: "Shift with Left, Right", does: "one turn back, forward" },
    { keys: "Page Up, Page Down", does: "one game back, forward" },
    { keys: "Home, End", does: "the start, the end" },
  ]);
