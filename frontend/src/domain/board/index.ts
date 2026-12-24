/**
 * The board domain (BG-14): positions and display pip counts, dice and cube state, the
 * board fixture parser, and `BoardGeometry`, which lays the board out in checker
 * diameters. Pure TypeScript: no React, no DOM, no I/O, and no game rules (ADR-003).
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
