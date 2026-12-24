import { describe, expect, it } from "vitest";

import { parseReplaySearch } from "./replay-search";

describe("parseReplaySearch", () => {
  it.each([
    { name: "a number", search: { frame: 7 }, frame: 7 },
    { name: "the first frame", search: { frame: 1 }, frame: 1 },
    { name: "no frame", search: {}, frame: undefined },
    { name: "zero", search: { frame: 0 }, frame: undefined },
    { name: "a negative number", search: { frame: -3 }, frame: undefined },
    { name: "a fraction", search: { frame: 1.5 }, frame: undefined },
    { name: "text", search: { frame: "twelve" }, frame: undefined },
    { name: "a numeric string", search: { frame: "7" }, frame: undefined },
    { name: "null", search: { frame: null }, frame: undefined },
    { name: "another key", search: { other: 3 }, frame: undefined },
  ])("reads $name as the frame $frame", ({ search, frame }) => {
    expect(parseReplaySearch(search)).toStrictEqual({ frame });
  });
});
