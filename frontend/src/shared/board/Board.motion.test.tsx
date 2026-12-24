import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { BoardGeometry, CENTERED_CUBE, NO_DICE } from "../../domain/board";
import { positionOf } from "../../test/builders/board";
import { boardElement, renderBoard } from "../../test/render-board";
import type { BoardMotion } from "./board-motion";

// Black's blot on its 18 point is White's 7 point.
const BEFORE = positionOf({ white: { 13: 2, 8: 1 }, black: { 18: 1 } });
const AFTER = positionOf({ white: { 13: 1, 8: 1, 7: 1 }, black: { 25: 1 } });
const GEOMETRY = new BoardGeometry(1, { viewer: "white", homeSide: "right" });
const HOP: BoardMotion = {
  id: 1,
  kind: "move",
  side: "white",
  move: { from: 13, to: 7, hit: true },
  before: BEFORE,
  durationMs: 330,
};

function spyAnimate() {
  return vi.spyOn(Element.prototype, "animate");
}

function animated(spy: ReturnType<typeof spyAnimate>): readonly string[] {
  return spy.mock.contexts.map(
    (element) =>
      (element as Element).getAttribute("data-checker") ??
      `die ${(element as Element).getAttribute("data-die") ?? "?"}`,
  );
}

function translateOf(spy: ReturnType<typeof spyAnimate>, call: number): string {
  const [keyframes] = spy.mock.calls[call] ?? [];
  const [first] = Array.isArray(keyframes) ? keyframes : [];
  return String(first?.transform);
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Board motion", () => {
  it("flies the moved checker from its old place, and the hit checker to the bar", () => {
    const spy = spyAnimate();

    renderBoard({
      view: { position: AFTER, dice: NO_DICE, cube: CENTERED_CUBE },
      viewer: "white",
      motion: HOP,
    });

    expect(animated(spy)).toEqual(["white-7-0", "black-25-0"]);
    const from = GEOMETRY.checkerCenter(GEOMETRY.placeOf("white", 13), 1, 2);
    const to = GEOMETRY.checkerCenter(GEOMETRY.placeOf("white", 7), 0, 1);
    expect(translateOf(spy, 0)).toBe(
      `translate(${String(from.x - to.x)}px, ${String(from.y - to.y)}px)`,
    );
    expect(spy.mock.calls[0]?.[1]).toMatchObject({ duration: 330 });
  });

  it("animates once per motion, however often the board renders", () => {
    const spy = spyAnimate();
    const view = { position: AFTER, dice: NO_DICE, cube: CENTERED_CUBE };
    const { rerender } = renderBoard({ view, viewer: "white", motion: HOP });

    rerender(boardElement({ view, viewer: "white", motion: HOP, label: "Board" }));
    expect(spy).toHaveBeenCalledTimes(2);
    rerender(boardElement({ view, viewer: "white", motion: { ...HOP, id: 2 } }));

    expect(spy).toHaveBeenCalledTimes(4);
  });

  it("tumbles both dice", () => {
    const spy = spyAnimate();

    renderBoard({
      view: {
        position: AFTER,
        dice: { kind: "rolled", roller: "white", values: [6, 1] },
        cube: CENTERED_CUBE,
      },
      viewer: "white",
      motion: { id: 3, kind: "dice", durationMs: 400 },
    });

    expect(animated(spy)).toEqual(["die 6", "die 1"]);
    expect(spy.mock.calls[0]?.[1]).toMatchObject({ duration: 400 });
  });

  it("moves nothing without a motion, or without rolled dice", () => {
    const spy = spyAnimate();

    renderBoard({
      view: { position: AFTER, dice: NO_DICE, cube: CENTERED_CUBE },
      viewer: "white",
      motion: { id: 4, kind: "dice", durationMs: 400 },
    });
    renderBoard({
      view: { position: AFTER, dice: NO_DICE, cube: CENTERED_CUBE },
      viewer: "white",
    });

    expect(spy).not.toHaveBeenCalled();
    expect(screen.getAllByRole("group", { name: "Backgammon board" })).toHaveLength(2);
  });
});
