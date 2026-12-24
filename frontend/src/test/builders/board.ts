import {
  type BoardPosition,
  createBoardPosition,
} from "../../domain/board/board-position";

/** Checker counts keyed by pip number (0 = off, 1 to 24 = points, 25 = bar). */
export type SparseCounts = Readonly<Partial<Record<number, number>>>;

/** One side's checkers in the opening position. */
export const OPENING_COUNTS: SparseCounts = { 6: 5, 8: 3, 13: 5, 24: 2 };

/**
 * Expands sparse counts into the 26 counts of one side, indexed by pip number.
 *
 * @param sparse - The pip numbers that hold checkers, with their counts.
 * @returns 26 counts; every pip number not listed holds 0 checkers.
 */
export function checkerCounts(sparse: SparseCounts): number[] {
  return Array.from({ length: 26 }, (_, pip) => sparse[pip] ?? 0);
}

/**
 * Builds a validated position from sparse counts; a side left out has no checkers.
 *
 * @param sides - Sparse counts for white and black, each in its own pip numbering.
 * @returns The frozen, branded position.
 */
export function positionOf(sides: {
  readonly white?: SparseCounts;
  readonly black?: SparseCounts;
}): BoardPosition {
  return createBoardPosition({
    white: checkerCounts(sides.white ?? {}),
    black: checkerCounts(sides.black ?? {}),
  });
}
