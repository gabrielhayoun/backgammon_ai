import { screen, within } from "@testing-library/react";
import fc from "fast-check";
import { describe, expect, it } from "vitest";

import { type BoardView, SIDES } from "../../domain/board";
import {
  cubeArb,
  diceArb,
  orientationArb,
  positionArb,
} from "../../test/arbitraries/board";
import { renderBoard } from "../../test/render-board";

/** Rendering is slower than pure maths, so these properties run fewer cases. */
const RENDER_RUNS = 25;

const viewArb: fc.Arbitrary<BoardView> = fc.record({
  position: positionArb,
  dice: diceArb,
  cube: cubeArb,
});

describe("board rendering properties", () => {
  it("renders any view in any orientation, with 27 buttons and every checker", () => {
    fc.assert(
      fc.property(viewArb, orientationArb, (view, orientation) => {
        const { unmount } = renderBoard({
          view,
          viewer: orientation.viewer,
          homeSide: orientation.homeSide,
        });
        const board = screen.getByRole("group", { name: "Backgammon board" });
        const drawn = screen
          .getByTestId("board-drawing")
          .querySelectorAll("[data-checker]");
        const checkers = SIDES.reduce(
          (total, side) =>
            total + view.position[side].reduce((sum, count) => sum + count, 0),
          0,
        );

        expect(within(board).getAllByRole("button")).toHaveLength(27);
        expect(drawn).toHaveLength(checkers);
        expect(within(board).queryAllByRole("img", { name: /dice/ })).toHaveLength(
          view.dice.kind === "rolled" ? 1 : 0,
        );
        unmount();
      }),
      { numRuns: RENDER_RUNS },
    );
  });
});
