import {
  type BoardTarget,
  type CubeState,
  type DiceState,
  type Side,
  SIDES,
  type TargetCounts,
} from "../../domain/board";

/** The board's accessible name when its page gives none. */
export const DEFAULT_BOARD_LABEL = "Backgammon board";

const SIDE_NAMES: Readonly<Record<Side, string>> = Object.freeze({
  white: "White",
  black: "Black",
});

/**
 * Names a side for people: the side's name, whatever colour the theme paints it.
 *
 * @param side - A side.
 * @returns `White` or `Black`.
 */
export function sideName(side: Side): string {
  return SIDE_NAMES[side];
}

function checkers(count: number): string {
  return count === 1 ? "checker" : "checkers";
}

function contents(counts: TargetCounts): string {
  const held = SIDES.filter((side) => counts[side] > 0).map(
    (side) => `${String(counts[side])} ${sideName(side)} ${checkers(counts[side])}`,
  );
  return held.length === 0 ? "empty" : held.join(" and ");
}

/**
 * Names a target of the board's overlay after what it holds, such as
 * `Point 13: 5 White checkers`, `Bar: 2 White checkers and 1 Black checker` or
 * `Black's tray: empty`. Points use the viewer's numbering, as the targets do.
 *
 * @param target - The target.
 * @param counts - Each side's checkers on it (`targetCounts`).
 * @returns The button's accessible name.
 */
export function describeTarget(target: BoardTarget, counts: TargetCounts): string {
  switch (target.kind) {
    case "point":
      return `Point ${String(target.point)}: ${contents(counts)}`;
    case "bar":
      return `Bar: ${contents(counts)}`;
    case "off": {
      const count = counts[target.side];
      const held =
        count === 0 ? "empty" : `${String(count)} ${checkers(count)} borne off`;
      return `${sideName(target.side)}'s tray: ${held}`;
    }
  }
}

/**
 * Adds the highlight to a target's name, so a highlight is never shown by colour alone.
 *
 * @param name - The target's name.
 * @returns The name followed by `, highlighted`.
 */
export function markHighlighted(name: string): string {
  return `${name}, highlighted`;
}

/**
 * Adds the input's state to a target's name (BG-27): the target whose checker is picked
 * up, or a target whose checker can be picked up.
 *
 * @param name - The target's name.
 * @param state - `selected`, `movable` or `none`.
 * @returns The name followed by `, selected` or `, can move`, or the name alone.
 */
export function markInput(
  name: string,
  state: "selected" | "movable" | "none",
): string {
  switch (state) {
    case "selected":
      return `${name}, selected`;
    case "movable":
      return `${name}, can move`;
    case "none":
      return name;
  }
}

/** Dice that a side has rolled. */
export type RolledDice = Extract<DiceState, { readonly kind: "rolled" }>;

/**
 * Names the dice on the board, such as `White's dice: 6 and 4`.
 *
 * @param dice - The dice a side has rolled.
 * @returns The dice's accessible name.
 */
export function describeDice(dice: RolledDice): string {
  const [first, second] = dice.values;
  return `${sideName(dice.roller)}'s dice: ${String(first)} and ${String(second)}`;
}

/**
 * Names the doubling cube with its true value, such as `Doubling cube: 1, in the middle`
 * or `Doubling cube: 2, owned by Black`, whatever its face shows.
 *
 * @param cube - The cube state.
 * @returns The cube's accessible name.
 */
export function describeCube(cube: CubeState): string {
  const where =
    cube.owner === "center" ? "in the middle" : `owned by ${sideName(cube.owner)}`;
  return `Doubling cube: ${String(cube.value)}, ${where}`;
}
