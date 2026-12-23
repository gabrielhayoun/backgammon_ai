import fc from "fast-check";

import {
  BOARD_PLACES,
  BoardGeometry,
  type BoardPlace,
  type HomeSide,
  type Orientation,
} from "../../domain/board/board-geometry";
import {
  BAR_PIP,
  type BoardPosition,
  createBoardPosition,
  OFF_PIP,
  PIP_NUMBER_COUNT,
  POINT_NUMBERS,
  type PointNumber,
  toOtherSidePoint,
  toPointNumber,
} from "../../domain/board/board-position";
import {
  type CubeOwner,
  type CubeState,
  type DiceState,
  type DieValue,
  NO_DICE,
  toCubeValue,
} from "../../domain/board/dice-and-cube";
import type { Side } from "../../domain/board/side";

/** Either side. */
export const sideArb: fc.Arbitrary<Side> = fc.constantFrom("white", "black");

/** Either home side. */
export const homeSideArb: fc.Arbitrary<HomeSide> = fc.constantFrom("left", "right");

/** Any orientation. */
export const orientationArb: fc.Arbitrary<Orientation> = fc.record({
  viewer: sideArb,
  homeSide: homeSideArb,
});

/** Board widths, in pixels, from a thumbnail to a large desktop screen. */
export const boardWidthArb: fc.Arbitrary<number> = fc.double({
  min: 100,
  max: 4000,
  noNaN: true,
});

/** Any geometry: any width and orientation. */
export const geometryArb: fc.Arbitrary<BoardGeometry> = fc
  .tuple(boardWidthArb, orientationArb)
  .map(([width, orientation]) => BoardGeometry.forWidth(width, orientation));

/** Any point number. */
export const pointNumberArb: fc.Arbitrary<PointNumber> = fc.constantFrom(
  ...POINT_NUMBERS,
);

/** Any place: a point, a bar half or a tray half. */
export const placeArb: fc.Arbitrary<BoardPlace> = fc.constantFrom(...BOARD_PLACES);

const MAX_STACK = 15;
const stackSizeArb = fc.integer({ min: 0, max: MAX_STACK });

/** Who holds one point, and with how many checkers; `undefined` for an empty point. */
const occupancyArb = fc.option(
  fc.record({ owner: sideArb, count: fc.integer({ min: 1, max: MAX_STACK }) }),
  { nil: undefined },
);

/**
 * Any valid position: each point empty or held by one side with 1 to 15 checkers, and 0
 * to 15 checkers on each bar and in each tray. Checker totals vary on purpose: the board
 * must draw whatever it is given.
 */
export const positionArb: fc.Arbitrary<BoardPosition> = fc
  .record({
    // Indexed by white's point number minus one.
    points: fc.array(occupancyArb, { minLength: 24, maxLength: 24 }),
    bar: fc.record({ white: stackSizeArb, black: stackSizeArb }),
    off: fc.record({ white: stackSizeArb, black: stackSizeArb }),
  })
  .map(({ points, bar, off }) => {
    const heldBy = (side: Side, whitePoint: PointNumber): number => {
      const occupancy = points[whitePoint - 1];
      return occupancy?.owner === side ? occupancy.count : 0;
    };
    const countsOf = (side: Side): number[] =>
      Array.from({ length: PIP_NUMBER_COUNT }, (_, pip) => {
        if (pip === OFF_PIP) {
          return off[side];
        }
        if (pip === BAR_PIP) {
          return bar[side];
        }
        const point = toPointNumber(pip);
        return heldBy(side, side === "white" ? point : toOtherSidePoint(point));
      });
    return createBoardPosition({ white: countsOf("white"), black: countsOf("black") });
  });

/** Any die value. */
export const dieValueArb: fc.Arbitrary<DieValue> = fc.constantFrom(1, 2, 3, 4, 5, 6);

/** No dice, or any two dice rolled by either side. */
export const diceArb: fc.Arbitrary<DiceState> = fc.oneof(
  fc.constant(NO_DICE),
  fc.record({
    kind: fc.constant("rolled" as const),
    roller: sideArb,
    values: fc.tuple(dieValueArb, dieValueArb),
  }),
);

/** Any cube owner. */
export const cubeOwnerArb: fc.Arbitrary<CubeOwner> = fc.constantFrom(
  "center",
  "white",
  "black",
);

/** Any cube: a value from 1 to 4096 and any owner. */
export const cubeArb: fc.Arbitrary<CubeState> = fc.record({
  value: fc.integer({ min: 0, max: 12 }).map((exponent) => toCubeValue(2 ** exponent)),
  owner: cubeOwnerArb,
});

/** Any fixture id: kebab-case. */
export const fixtureIdArb: fc.Arbitrary<string> = fc.stringMatching(
  /^[a-z0-9]{1,8}(?:-[a-z0-9]{1,8}){0,3}$/,
);

/** Any description: at least one character that is not white space. */
export const descriptionArb: fc.Arbitrary<string> = fc
  .string({ minLength: 1, maxLength: 60 })
  .filter((text) => text.trim() !== "");
