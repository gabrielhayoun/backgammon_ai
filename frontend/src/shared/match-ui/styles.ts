/** The focus ring of the room's controls: the theme's focus colour (ADR-008). */
const FOCUS =
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus";

/** A button of the game room, in the theme's accent colour. */
export const BUTTON = [
  "rounded-md bg-ui-accent px-4 py-1.5 font-semibold text-ui-on-accent",
  "disabled:opacity-60",
  FOCUS,
].join(" ");

/** A secondary button, outlined in the accent colour. */
export const OUTLINED_BUTTON = [
  "rounded-md border border-ui-accent bg-ui-surface px-3 py-1 text-ui-text",
  "disabled:opacity-60",
  FOCUS,
].join(" ");

/** A small label, such as the Crawford badge, outlined in the accent colour. */
export const BADGE =
  "rounded-full border border-ui-accent px-2 py-0.5 text-sm font-semibold text-ui-text";

/** A panel of the game room. */
export const PANEL =
  "mx-4 grid gap-2 rounded-2xl border border-ui-border bg-ui-surface px-6 py-4 sm:mx-0";
