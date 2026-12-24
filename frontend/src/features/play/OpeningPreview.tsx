import {
  type BoardView,
  CENTERED_CUBE,
  countPips,
  createBoardPosition,
  NO_DICE,
  PIP_NUMBER_COUNT,
} from "../../domain/board";
import { Board } from "../../shared/board";

// Each side's checkers at the start of a game, by its own pip numbers. This is display
// data for the preview, not a rule: every position of a game comes from the server.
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
const OPENING_BOARD: BoardView = Object.freeze({
  position: createBoardPosition({ white: OPENING_COUNTS, black: OPENING_COUNTS }),
  dice: NO_DICE,
  cube: CENTERED_CUBE,
});

const PIP_COUNTS = `Pip counts: White ${String(countPips(OPENING_BOARD.position, "white"))}, Black ${String(countPips(OPENING_BOARD.position, "black"))}`;

/** The board in the opening position, as the home page showed it in M1. */
export function OpeningPreview() {
  return (
    <figure className="grid content-start gap-2">
      <Board
        view={OPENING_BOARD}
        viewer="white"
        label="The board, set up for a new game"
      />
      <figcaption className="mx-4 rounded-xl border border-ui-border bg-ui-surface px-4 py-2 sm:mx-0">
        {PIP_COUNTS}
      </figcaption>
    </figure>
  );
}
