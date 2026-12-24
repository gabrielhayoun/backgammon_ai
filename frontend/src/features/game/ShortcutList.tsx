import { SHORTCUT_KEYS } from "./shortcuts";

const HELP: readonly (readonly [string, string])[] = [
  ["Arrow keys, Home, End", "move between the points, the bar and the trays"],
  ["Enter or Space", "pick up a checker, or put it down"],
  [SHORTCUT_KEYS.cancel, "put the checker back, or close the choices"],
  [SHORTCUT_KEYS.roll, "roll the dice"],
  [SHORTCUT_KEYS.double, "double"],
  [SHORTCUT_KEYS.undo, "undo the last move"],
  [SHORTCUT_KEYS.confirm, "confirm the play"],
  [SHORTCUT_KEYS.resign, "show the resign levels"],
  [SHORTCUT_KEYS.notation, "type moves, such as 13/7 8/7"],
];

/** The room's keyboard shortcuts (BG-27), behind a disclosure. */
export function ShortcutList() {
  return (
    <details className="mx-4 rounded-xl border border-ui-border bg-ui-surface px-4 py-2 text-sm sm:mx-0">
      <summary className="cursor-pointer font-semibold">Keyboard shortcuts</summary>
      <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
        {HELP.map(([keys, what]) => (
          <div key={keys} className="contents">
            <dt>
              <kbd className="font-mono">{keys}</kbd>
            </dt>
            <dd>{what}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
