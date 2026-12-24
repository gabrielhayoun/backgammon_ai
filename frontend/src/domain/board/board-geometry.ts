import {
  BAR_PIP,
  type BoardPosition,
  isPointNumber,
  OFF_PIP,
  POINT_NUMBERS,
  type PointNumber,
  toOtherSidePoint,
} from "./board-position";
import { type CheckerId, checkerIdOf } from "./checker-id";
import type { CubeOwner } from "./dice-and-cube";
import { type Side, SIDES } from "./side";

/** The side of the board, left or right, that holds the viewer's home board and tray. */
export type HomeSide = "left" | "right";

/**
 * A place where checkers can be. Points use the viewer's numbering (point 1 is the
 * viewer's ace point); the bar and the bear-off tray have one half per side.
 */
export type BoardPlace =
  | { readonly kind: "point"; readonly point: PointNumber }
  | { readonly kind: "bar"; readonly side: Side }
  | { readonly kind: "off"; readonly side: Side };

/** One of the two playing fields: the home side of the bar, or the outer side. */
export type Field = "home" | "outer";

/** One checker of a position, with where to draw it. */
export interface PlacedChecker {
  /** Its side, pip number and rank, such as `white-6-0`; see {@link CheckerId}. */
  readonly id: CheckerId;
  readonly side: Side;
  readonly place: BoardPlace;
  /** The checker's rank in its stack; 0 is the one at the stack's base. */
  readonly stackIndex: number;
  /** How many checkers share the place. */
  readonly stackSize: number;
  /** A square one checker diameter wide, or a slab in a tray. */
  readonly rect: Rect;
}

/**
 * How the board is turned for its viewer. The viewer's side is always drawn at the
 * bottom; `homeSide` puts the home board, the bear-off tray and the viewer's dice on the
 * left or the right by mirroring the geometry, never by transforming the drawing.
 */
export interface Orientation {
  readonly viewer: Side;
  readonly homeSide: HomeSide;
}

/** A position on the board, in pixels from its top-left corner. */
export interface Vec2 {
  readonly x: number;
  readonly y: number;
}

/** A width and a height, in pixels. */
export interface Size {
  readonly width: number;
  readonly height: number;
}

/** An axis-aligned rectangle, in pixels from the board's top-left corner. */
export interface Rect {
  readonly x: number;
  readonly y: number;
  readonly width: number;
  readonly height: number;
}

const FRAME = 0.3;
const CUBE_RAIL = 1.2;
const QUADRANT = 6;
const BAR = 1.2;
const TRAY = 1.2;
const POINT_LENGTH = 5;
const CENTER_GAP = 1.4;
const STACK_CAPACITY = 5;
const TRAY_CAPACITY = 15;
const BOARD_WIDTH = 2 * FRAME + CUBE_RAIL + 2 * QUADRANT + BAR + TRAY;
const BOARD_HEIGHT = 2 * FRAME + 2 * POINT_LENGTH + CENTER_GAP;

/**
 * The board's proportions, in checker diameters. A point is one diameter wide, so the
 * six points of a quadrant span `quadrant`. The tray and the cube rail are as wide as the
 * bar, which keeps points at least 24 px wide on a 390 px wide board.
 */
export const BOARD_PROPORTIONS = Object.freeze({
  /** Border around the playing area, on all four sides. */
  frame: FRAME,
  /** Column for the doubling cube, on the side opposite the home side. */
  cubeRail: CUBE_RAIL,
  /** Width of six points. */
  quadrant: QUADRANT,
  /** Column between the outer field and the home field. */
  bar: BAR,
  /** Bear-off column, on the home side. */
  tray: TRAY,
  /** Length of a point, from the frame to its tip. */
  pointLength: POINT_LENGTH,
  /** Space between the tips of the top and bottom points. */
  centerGap: CENTER_GAP,
  /** Checkers a point or a bar half holds before its stack is compressed. */
  stackCapacity: STACK_CAPACITY,
  /** Borne-off checkers a tray half holds, as slabs, before they are compressed. */
  trayCapacity: TRAY_CAPACITY,
  /** Width of the whole board. */
  width: BOARD_WIDTH,
  /** Height of the whole board. */
  height: BOARD_HEIGHT,
});

/**
 * Every place, in a fixed order: points 1 to 24, then the bar of each side, then the
 * tray of each side (white first).
 */
export const BOARD_PLACES: readonly BoardPlace[] = Object.freeze([
  ...POINT_NUMBERS.map((point) => Object.freeze({ kind: "point", point } as const)),
  ...SIDES.map((side) => Object.freeze({ kind: "bar", side } as const)),
  ...SIDES.map((side) => Object.freeze({ kind: "off", side } as const)),
]);

/**
 * Finds the center of a rectangle.
 *
 * @param rect - Any rectangle.
 * @returns The point halfway across and halfway down.
 */
export function centerOf(rect: Rect): Vec2 {
  return { x: rect.x + rect.width / 2, y: rect.y + rect.height / 2 };
}

// The canonical layout, in checker diameters, with the home side on the right. A
// geometry mirrors it horizontally when the home side is on the left, then scales it.
const POINTS_PER_QUADRANT = 6;
const POINT_WIDTH = QUADRANT / POINTS_PER_QUADRANT;
const FIRST_TOP_ROW_POINT = 13;
const POINTS_PER_ROW = 12;
const X_CUBE_RAIL = FRAME;
const X_OUTER_FIELD = X_CUBE_RAIL + CUBE_RAIL;
const X_BAR = X_OUTER_FIELD + QUADRANT;
const X_HOME_FIELD = X_BAR + BAR;
const X_TRAY = X_HOME_FIELD + QUADRANT;
const Y_TOP = FRAME;
const Y_BOTTOM = BOARD_HEIGHT - FRAME;
const Y_MIDDLE = BOARD_HEIGHT / 2;

/** Whether a side is the one drawn at the bottom. */
type Perspective = "viewer" | "opponent";

function isTopRow(point: PointNumber): boolean {
  return point >= FIRST_TOP_ROW_POINT;
}

function canonicalPointRect(point: PointNumber): Rect {
  // Columns 0 to 11 from the left: the top row runs from 13 to 24, the bottom row from
  // 12 down to 1; columns 6 to 11 are past the bar.
  const column = isTopRow(point) ? point - FIRST_TOP_ROW_POINT : POINTS_PER_ROW - point;
  const x =
    column < POINTS_PER_QUADRANT
      ? X_OUTER_FIELD + column * POINT_WIDTH
      : X_HOME_FIELD + (column - POINTS_PER_QUADRANT) * POINT_WIDTH;
  const y = isTopRow(point) ? Y_TOP : Y_BOTTOM - POINT_LENGTH;
  return { x, y, width: POINT_WIDTH, height: POINT_LENGTH };
}

function canonicalHalfColumn(x: number, width: number, perspective: Perspective): Rect {
  switch (perspective) {
    case "viewer":
      return { x, y: Y_MIDDLE, width, height: Y_BOTTOM - Y_MIDDLE };
    case "opponent":
      return { x, y: Y_TOP, width, height: Y_MIDDLE - Y_TOP };
  }
}

function canonicalFullColumn(x: number, width: number): Rect {
  return { x, y: Y_TOP, width, height: Y_BOTTOM - Y_TOP };
}

/**
 * Where a stack of checkers grows: from `origin` (the middle of the stack's base) along
 * `direction` (+1 downwards, −1 upwards), over one point length, in `capacity` slots.
 */
interface Lane {
  readonly origin: Vec2;
  readonly direction: 1 | -1;
  readonly capacity: number;
}

const CHECKER_DIAMETER = 1;
const LANE_LENGTH = POINT_LENGTH;

function pointLane(point: PointNumber): Lane {
  // Point stacks start at the frame and grow towards the tip.
  const rect = canonicalPointRect(point);
  const x = rect.x + rect.width / 2;
  return isTopRow(point)
    ? { origin: { x, y: Y_TOP }, direction: 1, capacity: STACK_CAPACITY }
    : { origin: { x, y: Y_BOTTOM }, direction: -1, capacity: STACK_CAPACITY };
}

function barLane(perspective: Perspective): Lane {
  // Bar stacks start at the centre gap and grow towards their owner's frame.
  const x = X_BAR + BAR / 2;
  switch (perspective) {
    case "viewer":
      return {
        origin: { x, y: Y_MIDDLE + CENTER_GAP / 2 },
        direction: 1,
        capacity: STACK_CAPACITY,
      };
    case "opponent":
      return {
        origin: { x, y: Y_MIDDLE - CENTER_GAP / 2 },
        direction: -1,
        capacity: STACK_CAPACITY,
      };
  }
}

function trayLane(perspective: Perspective): Lane {
  // Borne-off slabs start at their owner's frame and grow towards the middle.
  const x = X_TRAY + TRAY / 2;
  switch (perspective) {
    case "viewer":
      return { origin: { x, y: Y_BOTTOM }, direction: -1, capacity: TRAY_CAPACITY };
    case "opponent":
      return { origin: { x, y: Y_TOP }, direction: 1, capacity: TRAY_CAPACITY };
  }
}

function canonicalCheckerRect(lane: Lane, stackIndex: number, stackSize: number): Rect {
  // Each checker fills one slot; a stack longer than the lane's capacity is compressed
  // evenly so that its last checker still ends at the end of the lane.
  const slot = LANE_LENGTH / lane.capacity;
  const spacing =
    stackSize <= lane.capacity ? slot : (LANE_LENGTH - slot) / (stackSize - 1);
  const centerY = lane.origin.y + lane.direction * (slot / 2 + stackIndex * spacing);
  return {
    x: lane.origin.x - CHECKER_DIAMETER / 2,
    y: centerY - slot / 2,
    width: CHECKER_DIAMETER,
    height: slot,
  };
}

function checkStackSlot(stackIndex: number, stackSize: number): void {
  if (!Number.isInteger(stackSize) || stackSize < 1) {
    throw new RangeError(
      `A stack holds a positive whole number of checkers, got ${String(stackSize)}.`,
    );
  }
  if (!Number.isInteger(stackIndex) || stackIndex < 0 || stackIndex >= stackSize) {
    throw new RangeError(
      `A stack index runs from 0 to ${String(stackSize - 1)}, got ${String(stackIndex)}.`,
    );
  }
}

function canonicalDiceAnchor(perspective: Perspective): Vec2 {
  // The roller's dice sit on the middle line: the viewer's over the home field, the
  // opponent's over the outer field.
  switch (perspective) {
    case "viewer":
      return { x: X_HOME_FIELD + QUADRANT / 2, y: Y_MIDDLE };
    case "opponent":
      return { x: X_OUTER_FIELD + QUADRANT / 2, y: Y_MIDDLE };
  }
}

const X_CUBE = X_CUBE_RAIL + CUBE_RAIL / 2;

function canonicalOwnedCubeAnchor(perspective: Perspective): Vec2 {
  // An owned cube sits in a square, as wide as the rail, at its owner's end of the rail.
  switch (perspective) {
    case "viewer":
      return { x: X_CUBE, y: Y_BOTTOM - CUBE_RAIL / 2 };
    case "opponent":
      return { x: X_CUBE, y: Y_TOP + CUBE_RAIL / 2 };
  }
}

/** Half-open containment: a rectangle owns its top and left edges, not the others. */
function contains(rect: Rect, at: Vec2): boolean {
  return (
    at.x >= rect.x &&
    at.x < rect.x + rect.width &&
    at.y >= rect.y &&
    at.y < rect.y + rect.height
  );
}

function oppositeHomeSide(homeSide: HomeSide): HomeSide {
  switch (homeSide) {
    case "left":
      return "right";
    case "right":
      return "left";
  }
}

function orientX(x: number, width: number, homeSide: HomeSide): number {
  switch (homeSide) {
    case "right":
      return x;
    case "left":
      return BOARD_WIDTH - x - width;
  }
}

function isPositiveFinite(value: number): boolean {
  return Number.isFinite(value) && value > 0;
}

/**
 * The layout of a backgammon board at one size and in one orientation: where the points,
 * the bar, the trays, the cube rail, the checkers, the dice and the cube go. The layout is
 * defined in checker diameters ({@link BOARD_PROPORTIONS}) and every method returns
 * pixels: one checker diameter is {@link BoardGeometry.unit} pixels.
 *
 * Instances are immutable: the orientation methods return a new geometry, and another
 * size needs another geometry. The same instance drives the SVG drawing and the HTML
 * input overlay, so both always agree.
 */
export class BoardGeometry {
  /** Pixels per checker diameter. */
  readonly unit: number;
  /** Whose side is at the bottom, and where the home side is. */
  readonly orientation: Orientation;
  /** The board's width, in pixels. */
  readonly width: number;
  /** The board's height, in pixels. */
  readonly height: number;

  /**
   * Builds a geometry with an explicit scale.
   *
   * @param unit - Pixels per checker diameter; 1 gives coordinates in diameters.
   * @param orientation - Whose side is at the bottom, and where the home side is.
   * @throws RangeError when `unit` is not a positive, finite number.
   */
  constructor(unit: number, orientation: Orientation) {
    if (!isPositiveFinite(unit)) {
      throw new RangeError(
        `A board unit (pixels per checker diameter) must be a positive, finite number, got ${String(unit)}.`,
      );
    }
    this.unit = unit;
    this.orientation = Object.freeze({
      viewer: orientation.viewer,
      homeSide: orientation.homeSide,
    });
    this.width = BOARD_WIDTH * unit;
    this.height = BOARD_HEIGHT * unit;
  }

  /**
   * Builds the geometry of a board of a given width.
   *
   * @param width - The board's width, in pixels.
   * @param orientation - Whose side is at the bottom, and where the home side is.
   * @returns A geometry exactly `width` pixels wide.
   * @throws RangeError when `width` is not a positive, finite number.
   */
  static forWidth(width: number, orientation: Orientation): BoardGeometry {
    if (!isPositiveFinite(width)) {
      throw new RangeError(
        `A board width must be a positive, finite number of pixels, got ${String(width)}.`,
      );
    }
    return new BoardGeometry(width / BOARD_WIDTH, orientation);
  }

  /**
   * Builds the geometry of the largest board that fits inside a box.
   *
   * @param box - The space available, in pixels.
   * @param orientation - Whose side is at the bottom, and where the home side is.
   * @returns A geometry as large as possible without exceeding the box in either direction.
   * @throws RangeError when a side of the box is not a positive, finite number.
   */
  static fitInto(box: Size, orientation: Orientation): BoardGeometry {
    if (!isPositiveFinite(box.width) || !isPositiveFinite(box.height)) {
      throw new RangeError(
        `A board box needs a positive, finite width and height, got ${String(box.width)} × ${String(box.height)}.`,
      );
    }
    const unit = Math.min(box.width / BOARD_WIDTH, box.height / BOARD_HEIGHT);
    return new BoardGeometry(unit, orientation);
  }

  /**
   * Builds the same-sized geometry for another orientation.
   *
   * @param orientation - Whose side is at the bottom, and where the home side is.
   * @returns A new geometry; this one is unchanged.
   */
  withOrientation(orientation: Orientation): BoardGeometry {
    return new BoardGeometry(this.unit, orientation);
  }

  /**
   * Builds the mirror image of this geometry: the same viewer, with the home side on the
   * other side. Mirroring twice gives back the original layout.
   *
   * @returns A new geometry; this one is unchanged.
   */
  mirrored(): BoardGeometry {
    return this.withOrientation({
      viewer: this.orientation.viewer,
      homeSide: oppositeHomeSide(this.orientation.homeSide),
    });
  }

  /**
   * Finds the column of a point: one checker diameter wide, from the frame to the tip.
   *
   * @param point - A point in the viewer's numbering; 1 to 12 are on the bottom row.
   * @returns The point's bounding rectangle.
   */
  pointRect(point: PointNumber): Rect {
    return this.#toScreen(canonicalPointRect(point));
  }

  /**
   * Finds the triangle to draw for a point.
   *
   * @param point - A point in the viewer's numbering.
   * @returns The two corners of its base on the frame, from left to right, then its tip,
   *   which points at the centre gap.
   */
  pointTriangle(point: PointNumber): readonly [Vec2, Vec2, Vec2] {
    const rect = this.pointRect(point);
    const top = rect.y;
    const bottom = rect.y + rect.height;
    const [baseY, tipY] = isTopRow(point) ? [top, bottom] : [bottom, top];
    return [
      { x: rect.x, y: baseY },
      { x: rect.x + rect.width, y: baseY },
      { x: rect.x + rect.width / 2, y: tipY },
    ];
  }

  /**
   * Finds the half of the bar where a side's hit checkers wait.
   *
   * @param side - Whose half: the viewer's is the bottom half.
   * @returns The half's rectangle.
   */
  barRect(side: Side): Rect {
    return this.#toScreen(canonicalHalfColumn(X_BAR, BAR, this.#perspectiveOf(side)));
  }

  /**
   * Finds the half of the bear-off tray where a side's borne-off checkers go. The tray is
   * on the home side.
   *
   * @param side - Whose half: the viewer's is the bottom half.
   * @returns The half's rectangle.
   */
  trayRect(side: Side): Rect {
    return this.#toScreen(canonicalHalfColumn(X_TRAY, TRAY, this.#perspectiveOf(side)));
  }

  /**
   * Finds the column the doubling cube sits in, on the side opposite the home side.
   *
   * @returns The rail's rectangle, from the top frame to the bottom frame.
   */
  cubeRailRect(): Rect {
    return this.#toScreen(canonicalFullColumn(X_CUBE_RAIL, CUBE_RAIL));
  }

  /**
   * Finds a playing field: the surface behind the points on one side of the bar,
   * centre gap included.
   *
   * @param field - `home` for the side holding both home boards, `outer` for the other.
   * @returns The field's rectangle.
   */
  fieldRect(field: Field): Rect {
    switch (field) {
      case "home":
        return this.#toScreen(canonicalFullColumn(X_HOME_FIELD, QUADRANT));
      case "outer":
        return this.#toScreen(canonicalFullColumn(X_OUTER_FIELD, QUADRANT));
    }
  }

  /**
   * Finds the rectangle of any place: a point's column, or a half of the bar or the tray.
   *
   * @param place - The place.
   * @returns Its rectangle.
   */
  placeRect(place: BoardPlace): Rect {
    switch (place.kind) {
      case "point":
        return this.pointRect(place.point);
      case "bar":
        return this.barRect(place.side);
      case "off":
        return this.trayRect(place.side);
    }
  }

  /**
   * Finds where a side's checkers at one of its pip numbers are: positions count each
   * side in its own numbering, and the viewer's point `p` is the opponent's `25 − p`.
   *
   * @param side - Whose numbering `pipNumber` is in.
   * @param pipNumber - 0 (borne off), 1 to 24 (a point) or 25 (the bar).
   * @returns The place, with points in the viewer's numbering.
   * @throws RangeError when `pipNumber` is not an integer from 0 to 25.
   */
  placeOf(side: Side, pipNumber: number): BoardPlace {
    if (pipNumber === OFF_PIP) {
      return { kind: "off", side };
    }
    if (pipNumber === BAR_PIP) {
      return { kind: "bar", side };
    }
    if (!isPointNumber(pipNumber)) {
      throw new RangeError(
        `A pip number is an integer from 0 (off) to 25 (bar), got ${String(pipNumber)}.`,
      );
    }
    const point =
      this.#perspectiveOf(side) === "viewer" ? pipNumber : toOtherSidePoint(pipNumber);
    return { kind: "point", point };
  }

  /**
   * Finds where to draw one checker of a stack. Up to five checkers sit one diameter
   * apart from the base of a point or a bar half (fifteen slabs in a tray); a taller
   * stack is compressed evenly, so every checker stays inside its place.
   *
   * @param place - Where the stack is.
   * @param stackIndex - The checker's rank in the stack; 0 is at the stack's base.
   * @param stackSize - How many checkers the stack holds.
   * @returns A square one checker diameter wide, or a slab a third as thick in a tray.
   * @throws RangeError when `stackSize` is not a positive integer, or `stackIndex` not an
   *   integer from 0 to `stackSize − 1`.
   */
  checkerRect(place: BoardPlace, stackIndex: number, stackSize: number): Rect {
    checkStackSlot(stackIndex, stackSize);
    return this.#toScreen(
      canonicalCheckerRect(this.#laneOf(place), stackIndex, stackSize),
    );
  }

  /**
   * Finds the center of one checker of a stack; see {@link BoardGeometry.checkerRect}.
   *
   * @param place - Where the stack is.
   * @param stackIndex - The checker's rank in the stack; 0 is at the stack's base.
   * @param stackSize - How many checkers the stack holds.
   * @returns The center of the checker's rectangle.
   * @throws RangeError for the same arguments as {@link BoardGeometry.checkerRect}.
   */
  checkerCenter(place: BoardPlace, stackIndex: number, stackSize: number): Vec2 {
    return centerOf(this.checkerRect(place, stackIndex, stackSize));
  }

  /**
   * Places every checker of a position.
   *
   * @param position - The position to draw.
   * @returns One entry per checker, with its stable id: white's first, then black's, each
   *   side by pip number from 0 (off) to 25 (bar), and each stack from its base.
   */
  layoutCheckers(position: BoardPosition): readonly PlacedChecker[] {
    return SIDES.flatMap((side) =>
      position[side].flatMap((stackSize, pipNumber) => {
        const place = this.placeOf(side, pipNumber);
        return Array.from({ length: stackSize }, (_, stackIndex) => ({
          id: checkerIdOf(side, pipNumber, stackIndex),
          side,
          place,
          stackIndex,
          stackSize,
          rect: this.checkerRect(place, stackIndex, stackSize),
        }));
      }),
    );
  }

  /**
   * Finds the place under a position, for pointer input. Places are half-open
   * rectangles, so a shared edge belongs to the place on its right or below it.
   *
   * @param at - A position, in pixels from the board's top-left corner.
   * @returns The point column, bar half or tray half there, or `undefined` over the
   *   frame, the centre gap, the cube rail or outside the board.
   */
  hitTest(at: Vec2): BoardPlace | undefined {
    return BOARD_PLACES.find((place) => contains(this.placeRect(place), at));
  }

  /**
   * Finds where a side's dice go.
   *
   * @param roller - The side whose dice they are.
   * @returns The center of the pair, on the board's middle line: over the home field for
   *   the viewer, over the outer field for the opponent.
   */
  diceAnchor(roller: Side): Vec2 {
    return this.#toScreenVec(canonicalDiceAnchor(this.#perspectiveOf(roller)));
  }

  /**
   * Finds where the doubling cube goes, on the cube rail.
   *
   * @param owner - Who owns the cube; `center` when nobody does yet.
   * @returns The cube's center: halfway down the rail when centered, otherwise at its
   *   owner's end (the bottom for the viewer).
   */
  cubeAnchor(owner: CubeOwner): Vec2 {
    if (owner === "center") {
      return this.#toScreenVec({ x: X_CUBE, y: Y_MIDDLE });
    }
    return this.#toScreenVec(canonicalOwnedCubeAnchor(this.#perspectiveOf(owner)));
  }

  #laneOf(place: BoardPlace): Lane {
    switch (place.kind) {
      case "point":
        return pointLane(place.point);
      case "bar":
        return barLane(this.#perspectiveOf(place.side));
      case "off":
        return trayLane(this.#perspectiveOf(place.side));
    }
  }

  #perspectiveOf(side: Side): Perspective {
    return side === this.orientation.viewer ? "viewer" : "opponent";
  }

  #toScreenVec(vec: Vec2): Vec2 {
    return {
      x: orientX(vec.x, 0, this.orientation.homeSide) * this.unit,
      y: vec.y * this.unit,
    };
  }

  #toScreen(rect: Rect): Rect {
    return {
      x: orientX(rect.x, rect.width, this.orientation.homeSide) * this.unit,
      y: rect.y * this.unit,
      width: rect.width * this.unit,
      height: rect.height * this.unit,
    };
  }
}
