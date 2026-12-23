import { expect } from "vitest";

import type { Rect, Vec2 } from "../domain/board/board-geometry";

/**
 * Tolerance, in pixels, for comparing computed coordinates: a millionth of a pixel is
 * invisible, and far above floating-point noise on boards up to thousands of pixels wide.
 */
export const EPSILON = 1e-6;

const PRECISION = 1e9;
const CLOSE_DIGITS = 6;

function round(value: number): number {
  // Adding 0 turns -0 into 0, so that rounded values compare equal with toEqual.
  return Math.round(value * PRECISION) / PRECISION + 0;
}

/**
 * Rounds a rectangle to 9 decimals, so that small exact layouts compare with `toEqual`.
 *
 * @param rect - A computed rectangle.
 * @returns The same rectangle, rounded.
 */
export function roundRect(rect: Rect): Rect {
  return {
    x: round(rect.x),
    y: round(rect.y),
    width: round(rect.width),
    height: round(rect.height),
  };
}

/**
 * Rounds a vector to 9 decimals, so that small exact layouts compare with `toEqual`.
 *
 * @param vec - A computed position.
 * @returns The same position, rounded.
 */
export function roundVec(vec: Vec2): Vec2 {
  return { x: round(vec.x), y: round(vec.y) };
}

/**
 * Asserts that two rectangles are equal within a millionth of a pixel.
 *
 * @param actual - The computed rectangle.
 * @param expected - The rectangle it should be.
 */
export function expectCloseRect(actual: Rect, expected: Rect): void {
  expect(actual.x).toBeCloseTo(expected.x, CLOSE_DIGITS);
  expect(actual.y).toBeCloseTo(expected.y, CLOSE_DIGITS);
  expect(actual.width).toBeCloseTo(expected.width, CLOSE_DIGITS);
  expect(actual.height).toBeCloseTo(expected.height, CLOSE_DIGITS);
}

/**
 * Asserts that two positions are equal within a millionth of a pixel.
 *
 * @param actual - The computed position.
 * @param expected - The position it should be.
 */
export function expectCloseVec(actual: Vec2, expected: Vec2): void {
  expect(actual.x).toBeCloseTo(expected.x, CLOSE_DIGITS);
  expect(actual.y).toBeCloseTo(expected.y, CLOSE_DIGITS);
}

/**
 * Tells whether one rectangle lies inside another, edges included, within the tolerance.
 *
 * @param inner - The rectangle that should be inside.
 * @param outer - The rectangle that should contain it.
 * @returns `true` when `inner` does not stick out of `outer` by more than the tolerance.
 */
export function isInside(inner: Rect, outer: Rect): boolean {
  return (
    inner.x >= outer.x - EPSILON &&
    inner.y >= outer.y - EPSILON &&
    inner.x + inner.width <= outer.x + outer.width + EPSILON &&
    inner.y + inner.height <= outer.y + outer.height + EPSILON
  );
}

/**
 * Tells whether two rectangles share some area: touching edges do not count.
 *
 * @param a - One rectangle.
 * @param b - Another rectangle.
 * @returns `true` when they overlap by more than the tolerance in both directions.
 */
export function overlaps(a: Rect, b: Rect): boolean {
  const sharedWidth = Math.min(a.x + a.width, b.x + b.width) - Math.max(a.x, b.x);
  const sharedHeight = Math.min(a.y + a.height, b.y + b.height) - Math.max(a.y, b.y);
  return sharedWidth > EPSILON && sharedHeight > EPSILON;
}

/**
 * Tells whether a position is on a rectangle, edges included, within the tolerance.
 *
 * @param rect - The rectangle.
 * @param at - The position.
 * @returns `true` when `at` is inside `rect` or on its border.
 */
export function isOnRect(rect: Rect, at: Vec2): boolean {
  return isInside({ ...at, width: 0, height: 0 }, rect);
}

/**
 * Tells whether a position is well inside a rectangle, away from its border.
 *
 * @param rect - The rectangle.
 * @param at - The position.
 * @returns `true` when `at` is inside `rect` by more than the tolerance on every side.
 */
export function isWellInside(rect: Rect, at: Vec2): boolean {
  return (
    at.x > rect.x + EPSILON &&
    at.x < rect.x + rect.width - EPSILON &&
    at.y > rect.y + EPSILON &&
    at.y < rect.y + rect.height - EPSILON
  );
}

/**
 * Reflects a rectangle across the vertical centre line of a board.
 *
 * @param rect - A rectangle on the board.
 * @param boardWidth - The board's width.
 * @returns The mirror image.
 */
export function mirrorRect(rect: Rect, boardWidth: number): Rect {
  return { ...rect, x: boardWidth - rect.x - rect.width };
}

/**
 * Reflects a position across the vertical centre line of a board.
 *
 * @param vec - A position on the board.
 * @param boardWidth - The board's width.
 * @returns The mirror image.
 */
export function mirrorVec(vec: Vec2, boardWidth: number): Vec2 {
  return { x: boardWidth - vec.x, y: vec.y };
}

/**
 * Scales a rectangle about the board's top-left corner.
 *
 * @param rect - A rectangle on the board.
 * @param factor - The scale factor.
 * @returns The scaled rectangle.
 */
export function scaleRect(rect: Rect, factor: number): Rect {
  return {
    x: rect.x * factor,
    y: rect.y * factor,
    width: rect.width * factor,
    height: rect.height * factor,
  };
}
