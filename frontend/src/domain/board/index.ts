/**
 * The board domain (BG-14, BG-15): positions and display pip counts, dice and cube state,
 * the board fixture parser, `BoardGeometry`, which lays the board out in checker
 * diameters, checker ids, the 27 targets of the board's input overlay and the keyboard
 * navigation over them. Pure TypeScript: no React, no DOM, no I/O, and no game rules
 * (ADR-003).
 *
 * @packageDocumentation
 */

export type {
  BoardFixture,
  FixtureId,
  FixtureIssue,
  FixtureParseResult,
} from "./board-fixtures";
export {
  BOARD_FIXTURE_FORMAT,
  BOARD_FIXTURE_VERSION,
  formatFixtureIssue,
  isFixtureId,
  parseBoardFixtures,
} from "./board-fixtures";
export type {
  BoardPlace,
  Field,
  HomeSide,
  Orientation,
  PlacedChecker,
  Rect,
  Size,
  Vec2,
} from "./board-geometry";
export {
  BOARD_PLACES,
  BOARD_PROPORTIONS,
  BoardGeometry,
  centerOf,
} from "./board-geometry";
export type { BoardRow, FocusCursor, FocusMove } from "./board-navigation";
export { FOCUS_MOVES, focusCursorAt, moveFocus } from "./board-navigation";
export type {
  BoardPosition,
  BoardPositionInput,
  PointNumber,
  PositionIssue,
} from "./board-position";
export {
  BAR_PIP,
  countCheckers,
  countPips,
  createBoardPosition,
  findPositionIssue,
  isPointNumber,
  OFF_PIP,
  PIP_NUMBER_COUNT,
  POINT_NUMBERS,
  toOtherSidePoint,
  toPointNumber,
} from "./board-position";
export type { BoardTarget, BoardTargetKey, TargetCounts } from "./board-targets";
export {
  BOARD_TARGETS,
  targetCounts,
  targetKey,
  targetOfPlace,
  targetRect,
} from "./board-targets";
export type { BoardView } from "./board-view";
export type { CheckerId } from "./checker-id";
export { checkerIdOf } from "./checker-id";
export type {
  CubeOwner,
  CubeState,
  CubeValue,
  DiceState,
  DieValue,
} from "./dice-and-cube";
export {
  CENTERED_CUBE,
  isCubeOwner,
  isCubeValue,
  isDieValue,
  NO_DICE,
  toCubeValue,
} from "./dice-and-cube";
export type { Side } from "./side";
export { isSide, SIDES } from "./side";
