import type { BoardTarget, Side } from "../../domain/board";

/**
 * Makes the board take input (BG-27): presses and drags of one side's checkers. What a
 * press or a drop means is the caller's: the board only reports them.
 */
export interface BoardInput {
  /** The side whose checkers are picked up and dragged. */
  readonly side: Side;
  /** Where that side's checkers can be picked up: these targets can be dragged. */
  readonly movable: readonly BoardTarget[];
  /** The target whose checker is picked up: outlined with dashes, named "selected". */
  readonly selected: BoardTarget | null;
  /** A target was pressed: clicked, tapped, or Enter or Space on it. */
  readonly onPress: (target: BoardTarget) => void;
  /** A pointer started dragging the top checker of a movable target. */
  readonly onDragStart: (target: BoardTarget) => void;
  /** The drag ended over a target, or `null` off the board or when it was cancelled. */
  readonly onDragEnd: (target: BoardTarget | null) => void;
}
