import { describe, expect, it } from "vitest";

import { parseMatchLength } from "./scoring";

describe("parseMatchLength", () => {
  it.each([
    { text: "1", length: 1 },
    { text: " 13 ", length: 13 },
    { text: "64", length: 64 },
  ])("reads $text as $length", ({ text, length }) => {
    expect(parseMatchLength(text)).toEqual({ ok: true, length });
  });

  it.each(["0", "65", "2.5", "", "abc", "-3", "1e1"])("refuses %j", (text) => {
    expect(parseMatchLength(text).ok).toBe(false);
  });
});
