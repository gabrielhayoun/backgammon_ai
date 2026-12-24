import { isSide, type Side } from "./side";

/** The face value of one die. */
export type DieValue = 1 | 2 | 3 | 4 | 5 | 6;

const LOWEST_FACE = 1;
const HIGHEST_FACE = 6;

/**
 * Tells whether a value is a die face value: an integer from 1 to 6.
 *
 * @param value - Any value.
 * @returns `true` when `value` is a {@link DieValue}.
 */
export function isDieValue(value: unknown): value is DieValue {
  return (
    typeof value === "number" &&
    Number.isInteger(value) &&
    value >= LOWEST_FACE &&
    value <= HIGHEST_FACE
  );
}

/** The dice on the board: none, or the two dice a side has rolled. */
export type DiceState =
  | { readonly kind: "none" }
  | {
      readonly kind: "rolled";
      /** The side whose dice these are; they are drawn on its half of the board. */
      readonly roller: Side;
      readonly values: readonly [DieValue, DieValue];
    };

/** No dice on the board. */
export const NO_DICE: DiceState = Object.freeze({ kind: "none" });

declare const cubeValueBrand: unique symbol;

/** The value shown by the doubling cube: a power of two, at least 1. */
export type CubeValue = number & { readonly [cubeValueBrand]: true };

/**
 * Tells whether a value is a cube value: an integer power of two, at least 1.
 *
 * @param value - Any value.
 * @returns `true` when `value` is a {@link CubeValue}.
 */
export function isCubeValue(value: unknown): value is CubeValue {
  return (
    typeof value === "number" &&
    Number.isSafeInteger(value) &&
    value >= 1 &&
    Number.isInteger(Math.log2(value))
  );
}

/**
 * Brands a number as a cube value.
 *
 * @param value - A power of two, at least 1.
 * @returns The same number, typed as a {@link CubeValue}.
 * @throws RangeError when `value` is not a power of two.
 */
export function toCubeValue(value: number): CubeValue {
  if (!isCubeValue(value)) {
    throw new RangeError(
      `A cube value is a power of two from 1 upwards, got ${String(value)}.`,
    );
  }
  return value;
}

/** Who may turn the cube next: a side, or nobody yet (the cube is in the center). */
export type CubeOwner = Side | "center";

/**
 * Tells whether a value names a cube owner: `"center"`, `"white"` or `"black"`.
 *
 * @param value - Any value.
 * @returns `true` when `value` is a {@link CubeOwner}.
 */
export function isCubeOwner(value: unknown): value is CubeOwner {
  return value === "center" || isSide(value);
}

/** The doubling cube as the board shows it. */
export interface CubeState {
  readonly value: CubeValue;
  readonly owner: CubeOwner;
}

/** The cube at the start of a game: in the center, at 1. */
export const CENTERED_CUBE: CubeState = Object.freeze({
  value: toCubeValue(1),
  owner: "center",
});
