import {
  BOARD_PROPORTIONS,
  type BoardGeometry,
  type BoardPlace,
  centerOf,
  type CheckerId,
  type CubeValue,
  type DieValue,
  type PlacedChecker,
  type Rect,
  type Side,
  type Vec2,
} from "../../domain/board";

/**
 * The board's drawing choices, in checker diameters (D): what `BoardGeometry` leaves to
 * the drawing, such as the radius of a checker or the size of a die. Multiply by the
 * geometry's `unit` to get pixels.
 */
export const DRAWING = Object.freeze({
  frameCorner: 0.2,
  /** The frame-coloured gap between the two tray compartments. */
  trayGap: 0.1,
  checkerRadius: 0.46,
  checkerRim: 0.05,
  slabInsetX: 0.06,
  slabInsetY: 0.03,
  slabCorner: 0.06,
  slabRim: 0.04,
  markerDotRadius: 0.13,
  markerRingRadius: 0.22,
  markerRingWidth: 0.06,
  markerCrossArm: 0.2,
  markerCrossWidth: 0.08,
  markerDiamond: 0.2,
  countRadius: 0.3,
  countRim: 0.04,
  countFont: 0.34,
  dieSize: 0.9,
  dieCorner: 0.14,
  dieEdge: 0.04,
  dieGap: 0.2,
  pipRadius: 0.085,
  /** How far the outer pips sit from the centre of a die, across and down. */
  pipOffset: 0.24,
  cubeSize: 0.9,
  cubeCorner: 0.12,
  cubeEdge: 0.05,
  /** Font sizes of the cube's face for one or two digits, three, and four. */
  cubeFontLarge: 0.5,
  cubeFontMedium: 0.38,
  cubeFontSmall: 0.3,
  highlightWidth: 0.1,
});

function square(center: Vec2, side: number): Rect {
  return { x: center.x - side / 2, y: center.y - side / 2, width: side, height: side };
}

/**
 * Places the two dice of a roll, side by side and centred on the geometry's dice anchor.
 *
 * @param anchor - The centre of the pair (`diceAnchor`).
 * @param unit - Pixels per checker diameter.
 * @returns The first die's square, then the second's.
 */
export function diceRects(anchor: Vec2, unit: number): readonly [Rect, Rect] {
  const offset = ((DRAWING.dieSize + DRAWING.dieGap) / 2) * unit;
  const side = DRAWING.dieSize * unit;
  return [
    square({ x: anchor.x - offset, y: anchor.y }, side),
    square({ x: anchor.x + offset, y: anchor.y }, side),
  ];
}

/**
 * Finds the box around both dice of a roll, where the overlay names them.
 *
 * @param anchor - The centre of the pair (`diceAnchor`).
 * @param unit - Pixels per checker diameter.
 * @returns The smallest rectangle holding both dice.
 */
export function diceBounds(anchor: Vec2, unit: number): Rect {
  const [first, second] = diceRects(anchor, unit);
  return { ...first, width: second.x + second.width - first.x };
}

const TOP_LEFT: Vec2 = { x: -1, y: -1 };
const TOP_RIGHT: Vec2 = { x: 1, y: -1 };
const MIDDLE_LEFT: Vec2 = { x: -1, y: 0 };
const MIDDLE_RIGHT: Vec2 = { x: 1, y: 0 };
const CENTER: Vec2 = { x: 0, y: 0 };
const BOTTOM_LEFT: Vec2 = { x: -1, y: 1 };
const BOTTOM_RIGHT: Vec2 = { x: 1, y: 1 };

const PIP_LAYOUTS: Readonly<Record<DieValue, readonly Vec2[]>> = Object.freeze({
  1: [CENTER],
  2: [TOP_RIGHT, BOTTOM_LEFT],
  3: [TOP_RIGHT, CENTER, BOTTOM_LEFT],
  4: [TOP_LEFT, TOP_RIGHT, BOTTOM_LEFT, BOTTOM_RIGHT],
  5: [TOP_LEFT, TOP_RIGHT, CENTER, BOTTOM_LEFT, BOTTOM_RIGHT],
  6: [TOP_LEFT, MIDDLE_LEFT, BOTTOM_LEFT, TOP_RIGHT, MIDDLE_RIGHT, BOTTOM_RIGHT],
});

/**
 * Lays out the pips of a die face on a three-by-three grid around its centre.
 *
 * @param value - The face value.
 * @returns One offset per pip, each coordinate −1, 0 or 1; multiply by
 *   `DRAWING.pipOffset` and the unit to get pixels.
 */
export function diePipOffsets(value: DieValue): readonly Vec2[] {
  return PIP_LAYOUTS[value];
}

/**
 * Places the doubling cube: a square centred on the geometry's cube anchor.
 *
 * @param anchor - The cube's centre (`cubeAnchor`).
 * @param unit - Pixels per checker diameter.
 * @returns The cube's square.
 */
export function cubeRect(anchor: Vec2, unit: number): Rect {
  return square(anchor, DRAWING.cubeSize * unit);
}

const HIGHEST_FACE = 64;

/**
 * Chooses what the cube's face shows: 64 for a cube at 1, as on a real cube, and the
 * value otherwise. The cube's name always gives the true value.
 *
 * @param value - The cube's value.
 * @returns The text to draw.
 */
export function cubeFaceText(value: CubeValue): string {
  return String(value === 1 ? HIGHEST_FACE : value);
}

/**
 * Sizes the cube's text so that values above 64 still fit on the face.
 *
 * @param text - The face text.
 * @param unit - Pixels per checker diameter.
 * @returns The font size, in pixels.
 */
export function cubeFontSize(text: string, unit: number): number {
  const size =
    text.length <= 2
      ? DRAWING.cubeFontLarge
      : text.length === 3
        ? DRAWING.cubeFontMedium
        : DRAWING.cubeFontSmall;
  return size * unit;
}

/**
 * Tells how many checkers a place holds before the geometry compresses its stack: a
 * point or a half of the bar holds 5, a half of the tray 15 slabs.
 *
 * @param place - Any place.
 * @returns The place's capacity.
 */
export function stackCapacity(place: BoardPlace): number {
  return place.kind === "off"
    ? BOARD_PROPORTIONS.trayCapacity
    : BOARD_PROPORTIONS.stackCapacity;
}

/** The count drawn on a stack taller than its place holds. */
export interface StackCount {
  /** The id of the stack's top checker, which the count sits on. */
  readonly id: CheckerId;
  /** How many checkers the stack holds. */
  readonly count: number;
  /** The centre of the top checker. */
  readonly center: Vec2;
}

/**
 * Finds the stacks that need a count: those taller than their place holds, whose
 * checkers the geometry has drawn closer together.
 *
 * @param checkers - The placed checkers of a position (`layoutCheckers`).
 * @returns One count per such stack, on its top checker, in the checkers' order.
 */
export function stackCounts(checkers: readonly PlacedChecker[]): readonly StackCount[] {
  return checkers
    .filter(
      (checker) =>
        checker.stackIndex === checker.stackSize - 1 &&
        checker.stackSize > stackCapacity(checker.place),
    )
    .map((checker) => ({
      id: checker.id,
      count: checker.stackSize,
      center: centerOf(checker.rect),
    }));
}

/**
 * Finds one side's tray compartment: its half of the tray, shortened where the two
 * halves meet, so that the frame shows between them.
 *
 * @param geometry - The board's layout.
 * @param side - Whose compartment.
 * @returns The compartment's rectangle.
 */
export function trayCompartment(geometry: BoardGeometry, side: Side): Rect {
  const rect = geometry.trayRect(side);
  const cut = (DRAWING.trayGap / 2) * geometry.unit;
  const endsOnTheMiddle = rect.y + rect.height / 2 < geometry.height / 2;
  return endsOnTheMiddle
    ? { ...rect, height: rect.height - cut }
    : { ...rect, y: rect.y + cut, height: rect.height - cut };
}

/**
 * Moves every edge of a rectangle inwards.
 *
 * @param rect - Any rectangle.
 * @param by - How far, in the rectangle's units.
 * @returns The smaller rectangle.
 */
export function insetRect(rect: Rect, by: number): Rect {
  return {
    x: rect.x + by,
    y: rect.y + by,
    width: rect.width - 2 * by,
    height: rect.height - 2 * by,
  };
}

/**
 * Shapes a borne-off checker: the geometry's slab, inset so that neighbouring slabs and
 * the tray's sides do not touch it.
 *
 * @param rect - The slab's rectangle from the geometry (`checkerRect` in a tray).
 * @param unit - Pixels per checker diameter.
 * @returns The rectangle to draw.
 */
export function slabRect(rect: Rect, unit: number): Rect {
  const insetX = DRAWING.slabInsetX * unit;
  const insetY = DRAWING.slabInsetY * unit;
  return {
    x: rect.x + insetX,
    y: rect.y + insetY,
    width: rect.width - 2 * insetX,
    height: rect.height - 2 * insetY,
  };
}

/** A rectangle as CSS percentages of the board's box. */
export interface PercentBox {
  readonly left: string;
  readonly top: string;
  readonly width: string;
  readonly height: string;
}

function percent(part: number, whole: number): string {
  return `${String((part / whole) * 100)}%`;
}

/**
 * Places an overlay element over the drawing: the same rectangle, as percentages of the
 * board, so that the overlay scales with the SVG's `viewBox`.
 *
 * @param geometry - The geometry the rectangle comes from.
 * @param rect - A rectangle of that geometry.
 * @returns `left`, `top`, `width` and `height`, each a CSS percentage.
 */
export function percentBox(geometry: BoardGeometry, rect: Rect): PercentBox {
  return {
    left: percent(rect.x, geometry.width),
    top: percent(rect.y, geometry.height),
    width: percent(rect.width, geometry.width),
    height: percent(rect.height, geometry.height),
  };
}
