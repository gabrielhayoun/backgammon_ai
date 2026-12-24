import { describe, expect, it } from "vitest";

import { BoardGeometry, type Orientation } from "./board-geometry";
import {
  type BoardRow,
  type FocusCursor,
  type FocusMove,
  focusCursorAt,
  moveFocus,
} from "./board-navigation";
import { toPointNumber } from "./board-position";
import { type BoardTarget, type BoardTargetKey, targetKey } from "./board-targets";

const WHITE_HOME_RIGHT: Orientation = { viewer: "white", homeSide: "right" };
const WHITE_HOME_LEFT: Orientation = { viewer: "white", homeSide: "left" };
const BLACK_HOME_RIGHT: Orientation = { viewer: "black", homeSide: "right" };

function targetOf(key: BoardTargetKey): BoardTarget {
  if (key === "bar") {
    return { kind: "bar" };
  }
  if (key === "off-white" || key === "off-black") {
    return { kind: "off", side: key === "off-white" ? "white" : "black" };
  }
  return { kind: "point", point: toPointNumber(Number(key.slice("point-".length))) };
}

function cursor(key: BoardTargetKey, row: BoardRow): FocusCursor {
  return { target: targetOf(key), row };
}

function describeCursor(value: FocusCursor): string {
  return `${targetKey(value.target)} (${value.row})`;
}

function move(
  orientation: Orientation,
  from: FocusCursor,
  ...moves: readonly FocusMove[]
): string {
  const geometry = new BoardGeometry(1, orientation);
  return describeCursor(
    moves.reduce((current, next) => moveFocus(geometry, current, next), from),
  );
}

describe("focusCursorAt", () => {
  const geometry = new BoardGeometry(1, WHITE_HOME_RIGHT);

  it.each<[BoardTargetKey, BoardRow | undefined, string]>([
    ["point-1", undefined, "point-1 (bottom)"],
    ["point-13", undefined, "point-13 (top)"],
    ["point-13", "bottom", "point-13 (top)"],
    ["bar", undefined, "bar (bottom)"],
    ["bar", "top", "bar (top)"],
    ["off-black", "bottom", "off-black (top)"],
    ["off-white", "top", "off-white (bottom)"],
  ])("puts %s, preferring the %s row, in a row that holds it", (key, row, expected) => {
    const result =
      row === undefined
        ? focusCursorAt(geometry, targetOf(key))
        : focusCursorAt(geometry, targetOf(key), row);

    expect(describeCursor(result)).toBe(expected);
  });
});

describe("moveFocus with White at the bottom and the home side on the right", () => {
  // Bottom row: 12 11 10 9 8 7 | bar | 6 5 4 3 2 1 | White's tray.
  // Top row:    13 14 15 16 17 18 | bar | 19 20 21 22 23 24 | Black's tray.
  it.each<[BoardTargetKey, BoardRow, readonly FocusMove[], string]>([
    ["point-1", "bottom", ["left"], "point-2 (bottom)"],
    ["point-1", "bottom", ["right"], "off-white (bottom)"],
    ["point-1", "bottom", ["up"], "point-24 (top)"],
    ["point-1", "bottom", ["down"], "point-1 (bottom)"],
    ["point-1", "bottom", ["rowStart"], "point-12 (bottom)"],
    ["point-13", "top", ["rowEnd"], "off-black (top)"],
    ["point-13", "top", ["down"], "point-12 (bottom)"],
    ["point-7", "bottom", ["right"], "bar (bottom)"],
    ["point-7", "bottom", ["right", "right"], "point-6 (bottom)"],
    ["point-18", "top", ["right"], "bar (top)"],
    ["point-18", "top", ["right", "right"], "point-19 (top)"],
    ["point-6", "bottom", ["left", "left"], "point-7 (bottom)"],
    ["bar", "bottom", ["up"], "bar (top)"],
    ["bar", "top", ["up"], "bar (top)"],
    ["bar", "top", ["down", "left"], "point-7 (bottom)"],
    ["off-white", "bottom", ["up"], "off-black (top)"],
    ["off-white", "bottom", ["right"], "off-white (bottom)"],
    ["point-12", "bottom", ["left"], "point-12 (bottom)"],
    ["point-13", "top", ["left"], "point-13 (top)"],
  ])("from %s (%s), %o reaches %s", (key, row, moves, expected) => {
    expect(move(WHITE_HOME_RIGHT, cursor(key, row), ...moves)).toBe(expected);
  });
});

describe("moveFocus with the home side on the left", () => {
  // Bottom row: White's tray | 1 2 3 4 5 6 | bar | 7 8 9 10 11 12.
  it.each<[BoardTargetKey, BoardRow, readonly FocusMove[], string]>([
    ["point-1", "bottom", ["left"], "off-white (bottom)"],
    ["point-1", "bottom", ["right"], "point-2 (bottom)"],
    ["point-6", "bottom", ["right"], "bar (bottom)"],
    ["point-1", "bottom", ["rowEnd"], "point-12 (bottom)"],
    ["point-24", "top", ["rowStart"], "off-black (top)"],
  ])("from %s (%s), %o reaches %s", (key, row, moves, expected) => {
    expect(move(WHITE_HOME_LEFT, cursor(key, row), ...moves)).toBe(expected);
  });
});

describe("moveFocus with Black at the bottom", () => {
  it("puts Black's tray at the bottom and White's at the top", () => {
    expect(move(BLACK_HOME_RIGHT, cursor("off-black", "bottom"), "up")).toBe(
      "off-white (top)",
    );
  });

  it("first moves a cursor whose row no longer holds its target", () => {
    // White's tray was at the bottom while White was the viewer.
    expect(move(BLACK_HOME_RIGHT, cursor("off-white", "bottom"), "left")).toBe(
      "point-24 (top)",
    );
  });
});
