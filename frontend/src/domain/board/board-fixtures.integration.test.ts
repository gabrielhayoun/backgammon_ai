import { describe, expect, it } from "vitest";

import {
  BOARD_FIXTURES,
  boardFixture,
  RAW_BOARD_FIXTURES,
} from "../../test/fixtures/board-fixtures";
import { formatFixtureIssue, parseBoardFixtures } from "./board-fixtures";
import { BAR_PIP, countCheckers, countPips, OFF_PIP } from "./board-position";
import { SIDES } from "./side";

const CHECKERS_PER_SIDE = 15;
const UNSTACKED_CAPACITY = 5;

describe("the board fixture set", () => {
  it("parses without issue", () => {
    const result = parseBoardFixtures(RAW_BOARD_FIXTURES);

    expect(result.ok ? "parsed" : formatFixtureIssue(result.issue)).toBe("parsed");
  });

  it("holds the positions the board must render", () => {
    expect(BOARD_FIXTURES.map((fixture) => fixture.id)).toEqual([
      "opening",
      "bear-off",
      "on-the-bar",
      "tall-stack",
      "all-borne-off",
    ]);
  });

  it.each(BOARD_FIXTURES.map((fixture) => [fixture.id, fixture] as const))(
    "%s has 15 checkers per side, like a real game",
    (_id, fixture) => {
      for (const side of SIDES) {
        const total = fixture.position[side].reduce((sum, count) => sum + count, 0);

        expect(total, side).toBe(CHECKERS_PER_SIDE);
      }
    },
  );

  it.each<[string, number, number]>([
    ["opening", 167, 167],
    ["bear-off", 28, 35],
    ["on-the-bar", 179, 177],
    ["tall-stack", 84, 181],
    ["all-borne-off", 0, 71],
  ])("%s has the hand-computed pip counts", (id, white, black) => {
    const { position } = boardFixture(id);

    expect([countPips(position, "white"), countPips(position, "black")]).toEqual([
      white,
      black,
    ]);
  });

  it("has checkers of both sides on the bar", () => {
    const { position } = boardFixture("on-the-bar");

    expect(countCheckers(position, "white", BAR_PIP)).toBe(2);
    expect(countCheckers(position, "black", BAR_PIP)).toBe(1);
  });

  it("has a point with more than five checkers", () => {
    const { position } = boardFixture("tall-stack");

    expect(Math.max(...position.white, ...position.black)).toBeGreaterThan(
      UNSTACKED_CAPACITY,
    );
  });

  it("has borne-off checkers, up to a full tray", () => {
    expect(countCheckers(boardFixture("bear-off").position, "white", OFF_PIP)).toBe(6);
    expect(
      countCheckers(boardFixture("all-borne-off").position, "white", OFF_PIP),
    ).toBe(CHECKERS_PER_SIDE);
  });

  it("shows each side's dice and every cube owner", () => {
    const rollers = BOARD_FIXTURES.flatMap((fixture) =>
      fixture.dice.kind === "rolled" ? [fixture.dice.roller] : [],
    );
    const owners = BOARD_FIXTURES.map((fixture) => fixture.cube.owner);

    expect(new Set(rollers)).toEqual(new Set(["white", "black"]));
    expect(new Set(owners)).toEqual(new Set(["center", "white", "black"]));
  });

  it("throws when asked for a fixture that does not exist", () => {
    expect(() => boardFixture("no-such-fixture")).toThrow("no-such-fixture");
  });
});
