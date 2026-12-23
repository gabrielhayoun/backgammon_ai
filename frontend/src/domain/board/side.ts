/**
 * One of the two players' sides. The colour their checkers are drawn in comes from the
 * theme; the names only identify the side.
 */
export type Side = "white" | "black";

/** Both sides, white first: the order used whenever the board lists per-side data. */
export const SIDES: readonly Side[] = Object.freeze(["white", "black"] as const);

/**
 * Tells whether a value is one of the two side names.
 *
 * @param value - Any value, typically read from untrusted data.
 * @returns `true` when `value` is `"white"` or `"black"`.
 */
export function isSide(value: unknown): value is Side {
  return value === "white" || value === "black";
}
