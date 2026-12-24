import { describe, expect, it } from "vitest";

import { BAR_PIP, countCheckers, OFF_PIP } from "../board";
import { playGraph } from "../../test/play-graphs";
import { positionAfter } from "./move-position";

const OPENING = playGraph("opening-6-1").position;

describe("positionAfter", () => {
  it("moves one checker of the mover per move", () => {
    const after = positionAfter(OPENING, "white", [
      { from: 13, to: 7, hit: false },
      { from: 8, to: 7, hit: false },
    ]);

    expect(countCheckers(after, "white", 13)).toBe(4);
    expect(countCheckers(after, "white", 8)).toBe(2);
    expect(countCheckers(after, "white", 7)).toBe(2);
    expect(after.black).toEqual(OPENING.black);
  });

  it("sends a hit checker to its bar, in its own numbering", () => {
    const { position } = playGraph("hit-or-not");
    // White's 9 point is Black's 16 point.
    const before = countCheckers(position, "black", 16);

    const after = positionAfter(position, "white", [{ from: 13, to: 9, hit: true }]);

    expect(countCheckers(after, "black", 16)).toBe(before - 1);
    expect(countCheckers(after, "black", BAR_PIP)).toBe(
      countCheckers(position, "black", BAR_PIP) + 1,
    );
    expect(countCheckers(after, "white", 9)).toBe(1);
  });

  it("enters from the bar and bears off", () => {
    const entered = positionAfter(
      playGraph("black-bar-enter-with-a-hit").position,
      "black",
      [{ from: BAR_PIP, to: 24, hit: false }],
    );
    const borneOff = positionAfter(
      playGraph("last-checker-one-or-two-dice").position,
      "white",
      [{ from: 5, to: OFF_PIP, hit: false }],
    );

    expect(countCheckers(entered, "black", 24)).toBeGreaterThan(0);
    expect(countCheckers(borneOff, "white", OFF_PIP)).toBe(15);
  });

  it("leaves the position as it was without moves", () => {
    expect(positionAfter(OPENING, "white", [])).toEqual(OPENING);
  });

  it.each([
    { case: "a checker that is not there", move: { from: 12, to: 7, hit: false } },
    { case: "a hit on an empty point", move: { from: 13, to: 10, hit: true } },
  ])("refuses $case", ({ move }) => {
    expect(() => positionAfter(OPENING, "white", [move])).toThrow(RangeError);
  });
});
