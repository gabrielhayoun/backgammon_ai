import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { CLIP_BOARD_LABEL, ClipBoard } from "./ClipBoard";
import { type ClipFrame, DEFAULT_CLIP_SETTINGS } from "./clip-frame";
import { startingCounts } from "./clip-test-support";

const FRAME: ClipFrame = {
  position: { white: startingCounts(), black: startingCounts() },
  dice: { roller: "white", values: [6, 1] },
  move: { side: "white", start: 13, end: 7, hit: false },
};

describe("ClipBoard", () => {
  it("is the app's board, named for the spec, at the width of the clip", () => {
    render(
      <ClipBoard settings={{ ...DEFAULT_CLIP_SETTINGS, width: 270 }} frame={FRAME} />,
    );

    const board = screen.getByRole("group", { name: CLIP_BOARD_LABEL });
    expect(board.parentElement).toHaveStyle({ width: "270px" });
  });

  it("outlines the points of the latest move", () => {
    render(<ClipBoard settings={DEFAULT_CLIP_SETTINGS} frame={FRAME} />);

    const board = screen.getByRole("group", { name: CLIP_BOARD_LABEL });
    const outlined = within(board).getAllByRole("button", { name: /highlighted/ });
    expect(outlined.map((target) => target.getAttribute("aria-label")).sort()).toEqual([
      "Point 13: 5 White checkers, highlighted",
      "Point 7: empty, highlighted",
    ]);
  });
});
