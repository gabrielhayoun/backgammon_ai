/** What a keyboard shortcut of the game room asks for (BG-27, spec Q007). */
export type Shortcut =
  "roll" | "double" | "undo" | "confirm" | "resign" | "notation" | "cancel";

/** Each shortcut's key, as `aria-keyshortcuts` and the shortcut list write it. */
export const SHORTCUT_KEYS: Readonly<Record<Shortcut, string>> = Object.freeze({
  roll: "R",
  double: "D",
  undo: "U",
  confirm: "C",
  resign: "Q",
  notation: "N",
  cancel: "Escape",
});

const BY_KEY: ReadonlyMap<string, Shortcut> = new Map(
  Object.entries(SHORTCUT_KEYS).map(([shortcut, key]) => [
    key.toLowerCase(),
    shortcut as Shortcut,
  ]),
);

const TEXT_FIELDS: ReadonlySet<string> = new Set(["INPUT", "TEXTAREA", "SELECT"]);

function isTextField(target: EventTarget | null): boolean {
  return (
    target instanceof HTMLElement &&
    (TEXT_FIELDS.has(target.tagName) || target.isContentEditable)
  );
}

/**
 * Reads a key press as a shortcut of the room. Keys with Control, Meta or Alt, held keys,
 * and keys typed in a text field are left alone.
 *
 * @param event - A `keydown` event.
 * @returns The shortcut, or `undefined`.
 */
export function shortcutOf(event: KeyboardEvent): Shortcut | undefined {
  if (
    event.ctrlKey ||
    event.metaKey ||
    event.altKey ||
    event.repeat ||
    isTextField(event.target)
  ) {
    return undefined;
  }
  return BY_KEY.get(event.key.toLowerCase());
}
