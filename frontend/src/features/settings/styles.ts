/** The visible keyboard focus of every control in the editor (TY723). */
export const FOCUS =
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus";

/** The look of a text field, a list of choices or any other box the player types in. */
export const CONTROL = `rounded-md border border-ui-border bg-ui-surface px-2 py-1 ${FOCUS}`;

/**
 * The classes of a button of the editor.
 *
 * @param primary - `true` for the accent, the main action; `false` for a plain button.
 * @returns Tailwind classes made of theme colours only.
 */
export function buttonClass(primary: boolean): string {
  return `rounded-md px-4 py-1.5 font-semibold disabled:opacity-60 ${FOCUS} ${
    primary
      ? "bg-ui-accent text-ui-on-accent"
      : "border border-ui-border bg-ui-surface text-ui-text"
  }`;
}
