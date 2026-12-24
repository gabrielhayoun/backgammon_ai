import {
  type BoardView,
  createBoardPosition,
  OFF_PIP,
  PIP_NUMBER_COUNT,
  toCubeValue,
} from "../../domain/board";

// Display data for the editor's preview, not a rule: a middlegame in which every part of
// the drawing shows. Each side has 15 checkers, by its own pip numbers: points, one or
// two on the bar, and some borne off. Both sides sit on points of both colours, both
// have checkers on the bar and in their trays, both dice are drawn on the rolling side's
// half, and the cube stands at 2 on Black's rail.
function counts(entries: Readonly<Record<number, number>>): readonly number[] {
  return Array.from(
    { length: PIP_NUMBER_COUNT },
    (_, pipNumber) => entries[pipNumber] ?? 0,
  );
}

const BAR = 25;

/** The board the editor draws in the theme being edited. */
export const PREVIEW_BOARD: BoardView = {
  position: createBoardPosition({
    white: counts({ [OFF_PIP]: 2, 1: 1, 6: 4, 8: 3, 13: 3, 18: 1, [BAR]: 1 }),
    black: counts({ [OFF_PIP]: 1, 2: 2, 6: 3, 8: 3, 13: 3, 16: 1, [BAR]: 2 }),
  }),
  dice: { kind: "rolled", roller: "white", values: [6, 4] },
  cube: { value: toCubeValue(2), owner: "black" },
};
