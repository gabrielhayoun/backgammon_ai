import { describe, expect, it } from "vitest";

import { DEFAULT_CHOICE, parseMatchLength, toCreateMatchRequest } from "./new-game";

describe("toCreateMatchRequest", () => {
  it.each([
    {
      name: "a 5-point match against Random",
      choice: DEFAULT_CHOICE,
      request: {
        opponent: "random",
        format: { type: "match", length: 5 },
        difficulty: null,
      },
    },
    {
      name: "a 1-point match in hot-seat",
      choice: { ...DEFAULT_CHOICE, opponent: "hot_seat", length: "1" },
      request: {
        opponent: "hot_seat",
        format: { type: "match", length: 1 },
        difficulty: null,
      },
    },
    {
      name: "a money game against Random, without Jacoby",
      choice: { ...DEFAULT_CHOICE, format: "money", length: "not used" },
      request: {
        opponent: "random",
        format: { type: "money", jacoby: false },
        difficulty: null,
      },
    },
    {
      name: "a money game in hot-seat, with Jacoby",
      choice: {
        ...DEFAULT_CHOICE,
        opponent: "hot_seat",
        format: "money",
        jacoby: true,
      },
      request: {
        opponent: "hot_seat",
        format: { type: "money", jacoby: true },
        difficulty: null,
      },
    },
  ] as const)("asks for $name", ({ choice, request }) => {
    expect(toCreateMatchRequest(choice)).toEqual({ ok: true, request });
  });

  it("refuses a match whose length is not valid", () => {
    expect(toCreateMatchRequest({ ...DEFAULT_CHOICE, length: "65" })).toEqual({
      ok: false,
      error: "Choose a whole number of points from 1 to 64.",
    });
  });
});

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
