import { describe, expect, it } from "vitest";

import type { CheckerMove } from "./match-types";
import { formatMove, formatMoves } from "./notation";

function move(from: number, to: number, hit = false): CheckerMove {
  return { from, to, die: 1, hit };
}

describe("formatMove", () => {
  it.each([
    { move: move(13, 7), text: "13/7" },
    { move: move(25, 22), text: "bar/22" },
    { move: move(6, 0), text: "6/off" },
    { move: move(8, 5, true), text: "8/5*" },
    { move: move(25, 20, true), text: "bar/20*" },
  ])("writes $text", ({ move: checkerMove, text }) => {
    expect(formatMove(checkerMove)).toBe(text);
  });
});

describe("formatMoves", () => {
  it("writes the moves of a play in order, separated by spaces", () => {
    expect(formatMoves([move(13, 7), move(8, 7)])).toBe("13/7 8/7");
  });

  it("says when a play has no move", () => {
    expect(formatMoves([])).toBe("no move");
  });
});
