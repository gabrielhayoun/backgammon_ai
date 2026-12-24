import fc from "fast-check";
import { describe, expect, it } from "vitest";

import { geometryArb } from "../../test/arbitraries/board";
import { type BoardGeometry, centerOf } from "./board-geometry";
import {
  type BoardRow,
  type FocusCursor,
  FOCUS_MOVES,
  type FocusMove,
  focusCursorAt,
  moveFocus,
} from "./board-navigation";
import { BOARD_TARGETS, targetKey, targetRect } from "./board-targets";

const rowArb = fc.constantFrom<BoardRow>("top", "bottom");
const targetArb = fc.constantFrom(...BOARD_TARGETS);

/** Any geometry, with a cursor on any target, in a row that holds it. */
const geometryAndCursorArb = fc
  .tuple(geometryArb, targetArb, rowArb)
  .map(([geometry, target, row]) => ({
    geometry,
    cursor: focusCursorAt(geometry, target, row),
  }));

function key(cursor: FocusCursor): string {
  return `${targetKey(cursor.target)} (${cursor.row})`;
}

function reachable(geometry: BoardGeometry, start: FocusCursor): ReadonlySet<string> {
  // A breadth-first walk over every move from every cursor reached so far.
  const seen = new Map<string, FocusCursor>([[key(start), start]]);
  const queue: FocusCursor[] = [start];
  let next = queue.shift();
  while (next !== undefined) {
    for (const focusMove of FOCUS_MOVES) {
      const neighbour = moveFocus(geometry, next, focusMove);
      if (!seen.has(key(neighbour))) {
        seen.set(key(neighbour), neighbour);
        queue.push(neighbour);
      }
    }
    next = queue.shift();
  }
  return new Set([...seen.values()].map((cursor) => targetKey(cursor.target)));
}

function undoes(
  geometry: BoardGeometry,
  cursor: FocusCursor,
  forth: FocusMove,
  back: FocusMove,
): void {
  const moved = moveFocus(geometry, cursor, forth);
  if (key(moved) !== key(cursor)) {
    expect(key(moveFocus(geometry, moved, back))).toBe(key(cursor));
  }
}

describe("board navigation properties", () => {
  it("lands every move on a target its row holds", () => {
    fc.assert(
      fc.property(
        geometryAndCursorArb,
        fc.constantFrom(...FOCUS_MOVES),
        ({ geometry, cursor }, focusMove) => {
          const moved = moveFocus(geometry, cursor, focusMove);

          expect(key(focusCursorAt(geometry, moved.target, moved.row))).toBe(
            key(moved),
          );
        },
      ),
    );
  });

  it("undoes Left with Right, and Down with Up, whenever they moved", () => {
    fc.assert(
      fc.property(geometryAndCursorArb, ({ geometry, cursor }) => {
        undoes(geometry, cursor, "left", "right");
        undoes(geometry, cursor, "right", "left");
        undoes(geometry, cursor, "up", "down");
        undoes(geometry, cursor, "down", "up");
      }),
    );
  });

  it("reaches every target from any cursor", () => {
    fc.assert(
      fc.property(geometryAndCursorArb, ({ geometry, cursor }) => {
        expect(reachable(geometry, cursor)).toEqual(
          new Set(BOARD_TARGETS.map(targetKey)),
        );
      }),
    );
  });

  it("swaps Left and Right when the home side changes", () => {
    fc.assert(
      fc.property(geometryAndCursorArb, ({ geometry, cursor }) => {
        const mirrored = geometry.mirrored();

        expect(key(moveFocus(mirrored, cursor, "left"))).toBe(
          key(moveFocus(geometry, cursor, "right")),
        );
        expect(key(moveFocus(mirrored, cursor, "rowStart"))).toBe(
          key(moveFocus(geometry, cursor, "rowEnd")),
        );
      }),
    );
  });

  it("keeps Up and Down in the same column of the board", () => {
    fc.assert(
      fc.property(
        geometryAndCursorArb,
        fc.constantFrom<FocusMove>("up", "down"),
        ({ geometry, cursor }, focusMove) => {
          const moved = moveFocus(geometry, cursor, focusMove);

          expect(centerX(geometry, moved)).toBeCloseTo(centerX(geometry, cursor), 6);
        },
      ),
    );
  });
});

function centerX(geometry: BoardGeometry, cursor: FocusCursor): number {
  return centerOf(targetRect(geometry, cursor.target)).x;
}
