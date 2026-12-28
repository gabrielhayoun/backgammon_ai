import { describe, expect, it } from "vitest";

import { startingCounts } from "./clip-test-support";
import {
  type ClipFrame,
  clipHighlights,
  clipView,
  DEFAULT_CLIP_SETTINGS,
  parseClipFrame,
  parseClipSettings,
} from "./clip-frame";

function frame(overrides: Partial<ClipFrame> = {}): ClipFrame {
  return {
    position: { white: startingCounts(), black: startingCounts() },
    dice: null,
    move: null,
    ...overrides,
  };
}

describe("parseClipSettings", () => {
  it("reads the preset, the side at the bottom and the width", () => {
    expect(parseClipSettings("?preset=high-contrast&viewer=black&width=270")).toEqual({
      preset: "high-contrast",
      viewer: "black",
      width: 270,
    });
  });

  it.each(["", "?preset=nope&viewer=grey&width=abc", "?width=12", "?width=1.5"])(
    "falls back to the defaults for %j",
    (search) => {
      expect(parseClipSettings(search)).toEqual(DEFAULT_CLIP_SETTINGS);
    },
  );
});

describe("parseClipFrame", () => {
  it("keeps what the board needs and ignores what the composer reads", () => {
    const parsed = parseClipFrame({
      ...frame(),
      kind: "roll",
      comment: "Hello",
      ms: 900,
    });

    expect(parsed).toEqual(frame());
  });

  it.each([
    { position: { white: [1] } },
    { ...frame(), dice: { roller: "white", values: [1, 7] } },
    { ...frame(), move: { side: "white", start: 3, end: 5, hit: false } },
    { ...frame(), move: { side: "white", start: 25, end: 25, hit: false } },
  ])("refuses a frame no board could draw: %j", (data) => {
    expect(() => parseClipFrame(data)).toThrow();
  });
});

describe("clipView", () => {
  it("draws the position, the dice of the side that rolled and a cube in the middle", () => {
    const view = clipView(frame({ dice: { roller: "black", values: [6, 1] } }));

    expect(view.position.white[24]).toBe(2);
    expect(view.dice).toEqual({ kind: "rolled", roller: "black", values: [6, 1] });
    expect(view.cube).toEqual({ value: 1, owner: "center" });
  });

  it("draws no dice when the frame has none", () => {
    expect(clipView(frame()).dice).toEqual({ kind: "none" });
  });

  it("refuses a position that is not 26 counts for each side", () => {
    expect(() => clipView(frame({ position: { white: [1], black: [1] } }))).toThrow(
      RangeError,
    );
  });
});

describe("clipHighlights", () => {
  const moved = (side: "white" | "black", start: number, end: number) =>
    frame({ move: { side, start, end, hit: false } });

  it("outlines the two points of the viewer's own move", () => {
    expect(clipHighlights(moved("white", 13, 7), "white")).toEqual([
      { kind: "point", point: 13 },
      { kind: "point", point: 7 },
    ]);
  });

  it("numbers the other side's move from the viewer's side", () => {
    expect(clipHighlights(moved("black", 13, 7), "white")).toEqual([
      { kind: "point", point: 12 },
      { kind: "point", point: 18 },
    ]);
  });

  it("outlines the bar and the mover's tray", () => {
    expect(clipHighlights(moved("black", 25, 22), "white")).toEqual([
      { kind: "bar" },
      { kind: "point", point: 3 },
    ]);
    expect(clipHighlights(moved("black", 2, 0), "black")).toEqual([
      { kind: "point", point: 2 },
      { kind: "off", side: "black" },
    ]);
  });

  it("outlines nothing for a frame without a move", () => {
    expect(clipHighlights(frame(), "white")).toEqual([]);
  });
});
