/** The focus ring of the form's controls: the theme's focus colour (ADR-008). */
export const CONTROL =
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus";

/** A group of choices, boxed. */
export const FIELDSET = "grid gap-2 rounded-xl border border-ui-border px-4 pt-1 pb-3";

/** The title of a group. */
export const LEGEND = "px-1 font-semibold";

/** A control beside its label. */
export const OPTION = "flex items-center gap-2";

/** The "Points to win" field. */
export const NUMBER_INPUT = [
  "w-20 rounded-md border border-ui-accent bg-ui-surface px-2 py-1 text-ui-text",
  "disabled:opacity-60",
  CONTROL,
].join(" ");

/** Quiet text: a summary, a rating, a note. */
export const MUTED = "text-sm text-ui-text-muted";
