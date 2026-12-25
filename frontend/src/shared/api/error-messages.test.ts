import { describe, expect, it } from "vitest";

import { describeErrorCode } from "./error-messages";
import { zErrorCode } from "./generated/zod.gen";

describe("describeErrorCode", () => {
  it.each(zErrorCode.options)("has a sentence for %s", (code) => {
    const text = describeErrorCode(code);

    expect(text).toMatch(/^[A-Z].*\.$/);
  });

  it("gives every code its own sentence", () => {
    const texts = new Set(zErrorCode.options.map(describeErrorCode));

    expect(texts.size).toBe(zErrorCode.options.length);
  });

  it.each([
    { code: "STALE_TURN", text: "That came too late: the game had already moved on." },
    { code: "WRONG_SIDE", text: "It is not your turn." },
    {
      code: "BOT_UNAVAILABLE",
      text: "That opponent is not available any more: the list has been updated, choose another one.",
    },
    {
      code: "LIMIT_REACHED",
      text: "Too many requests, or too many matches in progress: finish or resign one of your matches, or wait a moment, then try again.",
    },
    {
      code: "UNSUPPORTED_PROTOCOL_VERSION",
      text: "This page is out of date: reload it.",
    },
  ] as const)("explains $code to the player", ({ code, text }) => {
    expect(describeErrorCode(code)).toBe(text);
  });
});
