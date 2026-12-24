import {
  type BoardView,
  CENTERED_CUBE,
  createBoardPosition,
  NO_DICE,
  PIP_NUMBER_COUNT,
} from "../../domain/board";

// Each side's checkers at the start of a game, by its own pip numbers. This is display
// data, not a rule: every position of a game comes from the server.
const OPENING_STACKS: ReadonlyMap<number, number> = new Map([
  [24, 2],
  [13, 5],
  [8, 3],
  [6, 5],
]);
const OPENING_COUNTS = Array.from(
  { length: PIP_NUMBER_COUNT },
  (_, pipNumber) => OPENING_STACKS.get(pipNumber) ?? 0,
);

/**
 * The board as a game starts, with no dice and the cube in the middle: what the play
 * page previews (BG-26), and what the replay shows for a moment of the match that has no
 * game yet (BG-45, spec Q009). It is a picture of the set-up, never a position the
 * client reasons about.
 */
export const OPENING_VIEW: BoardView = Object.freeze({
  position: createBoardPosition({ white: OPENING_COUNTS, black: OPENING_COUNTS }),
  dice: NO_DICE,
  cube: CENTERED_CUBE,
});
