import { describe, expect, it } from "vitest";

import { line } from "../../test/commentary";
import {
  ANNOUNCEMENT_GAP_MS,
  newestSeq,
  pendingLines,
  waitBefore,
} from "./announcement";

describe("pendingLines and newestSeq", () => {
  const lines = [line(2), line(4), line(4, { kind: "analysis" }), line(8)];

  it("keeps the lines after the seq already spoken", () => {
    expect(pendingLines(lines, 4).map((each) => each.seq)).toEqual([8]);
    expect(pendingLines(lines, 0)).toHaveLength(4);
    expect(pendingLines(lines, 8)).toEqual([]);
  });

  it("finds the newest seq, or 0 for no lines", () => {
    expect(newestSeq(lines)).toBe(8);
    expect(newestSeq([])).toBe(0);
  });
});

describe("waitBefore", () => {
  it("lets the region speak at once the first time", () => {
    expect(waitBefore(null, 1_000)).toBe(0);
  });

  it("waits for what is left of the gap, and never for a negative time", () => {
    expect(waitBefore(10_000, 11_000)).toBe(ANNOUNCEMENT_GAP_MS - 1_000);
    expect(waitBefore(10_000, 10_000 + ANNOUNCEMENT_GAP_MS)).toBe(0);
    expect(waitBefore(10_000, 99_000)).toBe(0);
  });

  it("takes the gap as an argument", () => {
    expect(waitBefore(0, 100, 500)).toBe(400);
  });
});
