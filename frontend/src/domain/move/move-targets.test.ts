import { describe, expect, it } from "vitest";

import { type BoardTarget, toPointNumber } from "../board";
import { pipOfTarget, targetOfPip } from "./move-targets";

const point = (value: number): BoardTarget => ({
  kind: "point",
  point: toPointNumber(value),
});

describe("targetOfPip and pipOfTarget", () => {
  it.each([
    { pip: 13, mover: "white", viewer: "white", target: point(13) },
    { pip: 13, mover: "black", viewer: "white", target: point(12) },
    { pip: 24, mover: "black", viewer: "black", target: point(24) },
    { pip: 25, mover: "white", viewer: "black", target: { kind: "bar" } },
    { pip: 0, mover: "black", viewer: "white", target: { kind: "off", side: "black" } },
  ] as const)(
    "puts $mover's pip $pip in front of $viewer, and back",
    ({ pip, mover, viewer, target }) => {
      expect(targetOfPip(pip, mover, viewer)).toEqual(target);
      expect(pipOfTarget(target, mover, viewer)).toBe(pip);
    },
  );

  it("finds no pip in the other side's tray", () => {
    expect(pipOfTarget({ kind: "off", side: "black" }, "white", "white")).toBeNull();
  });

  it("refuses a pip number off the board", () => {
    expect(() => targetOfPip(26, "white", "white")).toThrow(RangeError);
  });
});
