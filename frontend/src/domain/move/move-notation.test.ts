import { describe, expect, it } from "vitest";

import { playGraph } from "../../test/play-graphs";
import { MoveGraph } from "./move-graph";
import {
  formatMove,
  formatMoves,
  formatRoute,
  type NotationResult,
  resolveNotation,
} from "./move-notation";

function walk(id: string) {
  return MoveGraph.start(playGraph(id).graph);
}

function resolved(result: NotationResult): string {
  if (!result.ok) {
    return `${result.error.kind}: ${result.error.text}`;
  }
  return formatMoves(result.edges);
}

describe("formatMove and formatMoves", () => {
  it.each([
    { move: { from: 13, to: 7, hit: false }, text: "13/7" },
    { move: { from: 25, to: 22, hit: false }, text: "bar/22" },
    { move: { from: 6, to: 0, hit: false }, text: "6/off" },
    { move: { from: 9, to: 4, hit: true }, text: "9/4*" },
  ])("writes $text", ({ move, text }) => {
    expect(formatMove(move)).toBe(text);
  });

  it("writes a play's moves in order, or no move", () => {
    expect(
      formatMoves([
        { from: 13, to: 7, hit: false },
        { from: 8, to: 7, hit: false },
      ]),
    ).toBe("13/7 8/7");
    expect(formatMoves([])).toBe("no move");
  });
});

describe("formatRoute", () => {
  it("writes the chained moves of one checker as one path", () => {
    expect(
      formatRoute([
        { from: 13, to: 9, hit: true },
        { from: 9, to: 7, hit: false },
      ]),
    ).toBe("13/9*/7");
    expect(formatRoute([{ from: 25, to: 21, hit: true }])).toBe("bar/21*");
    expect(formatRoute([])).toBe("");
  });
});

describe("resolveNotation", () => {
  it.each([
    { id: "opening-6-1", text: "13/7 8/7", moves: "13/7 8/7" },
    { id: "opening-6-1", text: "8/7 13/7", moves: "8/7 13/7" },
    { id: "opening-6-1", text: "  13/7,  8/7 ", moves: "13/7 8/7" },
    { id: "opening-6-1", text: "13/6", moves: "13/7 7/6" },
    { id: "opening-6-1", text: "13/7/6", moves: "13/7 7/6" },
    { id: "opening-6-1", text: "13/7", moves: "13/7" },
    { id: "hit-or-not", text: "13/9*/7", moves: "13/9* 9/7" },
    { id: "hit-or-not", text: "13/9/7", moves: "13/9* 9/7" },
    { id: "hit-or-not", text: "6/2 6/4*", moves: "6/2 6/4*" },
    { id: "black-bar-enter-with-a-hit", text: "BAR/21 21/20", moves: "bar/21* 21/20" },
    { id: "bear-off-doubles", text: "6/4 4/2(2) 2/off", moves: "6/4 4/2 4/2 2/off" },
    { id: "last-checker-one-or-two-dice", text: "5/off", moves: "5/off" },
  ])("resolves $text in $id", ({ id, text, moves }) => {
    expect(resolved(resolveNotation(walk(id), text))).toBe(moves);
  });

  it.each([
    { id: "opening-6-1", text: "", error: "syntax: " },
    { id: "opening-6-1", text: "13-7", error: "syntax: 13-7" },
    { id: "opening-6-1", text: "13", error: "syntax: 13" },
    { id: "opening-6-1", text: "13/27", error: "syntax: 13/27" },
    { id: "opening-6-1", text: "13/7(5)", error: "syntax: 13/7(5)" },
    { id: "opening-6-1", text: "13/7(", error: "syntax: 13/7(" },
    { id: "opening-6-1", text: "13/12", error: "illegal: 13/12" },
    { id: "opening-6-1", text: "13/7 13/7", error: "illegal: 13/7" },
    { id: "hit-or-not", text: "13/7", error: "ambiguous: 13/7" },
    { id: "black-bar-enter-with-a-hit", text: "bar/20", error: "ambiguous: bar/20" },
  ])("refuses $text in $id", ({ id, text, error }) => {
    expect(resolved(resolveNotation(walk(id), text))).toBe(error);
  });

  it("names the routes of an ambiguous move", () => {
    const result = resolveNotation(walk("hit-or-not"), "13/7");

    expect(
      result.ok || result.error.kind !== "ambiguous"
        ? []
        : result.error.routes.map((route) => formatRoute(route.edges)),
    ).toEqual(["13/9*/7", "13/11/7"]);
  });

  it("starts from where the walk stands", () => {
    const root = walk("opening-6-1");
    const result = resolveNotation(root, "13/7");
    const after = result.ok ? root.follow(result.edges) : root;

    expect(resolved(resolveNotation(after, "8/7"))).toBe("8/7");
    expect(resolved(resolveNotation(after, "13/7"))).toBe("illegal: 13/7");
  });
});
