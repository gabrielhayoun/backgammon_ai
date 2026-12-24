import type { BoardPosition } from "./board-position";
import type { CubeState, DiceState } from "./dice-and-cube";

/**
 * What the board shows: where every checker is, the dice on the board and the doubling
 * cube. It is read-only data with no rules attached; a `BoardFixture` is one, and from M2
 * the game session provides it from the server's state.
 */
export interface BoardView {
  readonly position: BoardPosition;
  readonly dice: DiceState;
  readonly cube: CubeState;
}
