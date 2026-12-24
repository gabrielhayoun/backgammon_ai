import { describe, expect, it } from "vitest";

import {
  formatFixtureIssue,
  parseBoardFixtures,
} from "../../domain/board/board-fixtures";
import { GOLDEN_FIXTURES, RAW_GOLDEN_FIXTURES } from "./golden-fixtures";

const GOLDEN_COUNT = 61;

describe("the engine's golden positions", () => {
  it("parse as board fixtures, without issue", () => {
    const result = parseBoardFixtures(RAW_GOLDEN_FIXTURES);

    expect(result.ok ? "parsed" : formatFixtureIssue(result.issue)).toBe("parsed");
  });

  it("hold the 61 goldens of BG-8, each with the roll of the side to move", () => {
    expect(GOLDEN_FIXTURES).toHaveLength(GOLDEN_COUNT);
    expect(GOLDEN_FIXTURES.every((fixture) => fixture.dice.kind === "rolled")).toBe(
      true,
    );
  });

  it("start with the opening position and a 6-5", () => {
    expect(GOLDEN_FIXTURES[0]?.id).toBe("opening-6-5");
  });
});
