import fc from "fast-check";
import { describe, expect, it } from "vitest";

import { positionArb, sideArb } from "../../test/arbitraries/board";
import {
  BAR_PIP,
  countCheckers,
  countPips,
  createBoardPosition,
  OFF_PIP,
  toOtherSidePoint,
  toPointNumber,
} from "./board-position";
import type { Side } from "./side";

function otherSide(side: Side): Side {
  return side === "white" ? "black" : "white";
}

describe("countPips properties", () => {
  it("lowers a side's count by the distance one of its checkers moves, and only that side's", () => {
    fc.assert(
      fc.property(
        positionArb,
        sideArb,
        fc.integer({ min: OFF_PIP, max: BAR_PIP }),
        fc.integer({ min: OFF_PIP, max: BAR_PIP }),
        (position, side, from, to) => {
          const opponent = otherSide(side);
          fc.pre(from > to && countCheckers(position, side, from) > 0);
          fc.pre(
            to === OFF_PIP ||
              countCheckers(position, opponent, toOtherSidePoint(toPointNumber(to))) ===
                0,
          );
          const moved = position[side].map((count, pip) => {
            if (pip === from) {
              return count - 1;
            }
            return pip === to ? count + 1 : count;
          });
          const after = createBoardPosition(
            side === "white"
              ? { white: moved, black: position.black }
              : { white: position.white, black: moved },
          );

          expect(countPips(after, side)).toBe(countPips(position, side) - (from - to));
          expect(countPips(after, opponent)).toBe(countPips(position, opponent));
        },
      ),
    );
  });

  it("never counts a negative number of pips", () => {
    fc.assert(
      fc.property(positionArb, sideArb, (position, side) => {
        expect(countPips(position, side)).toBeGreaterThanOrEqual(0);
      }),
    );
  });
});
