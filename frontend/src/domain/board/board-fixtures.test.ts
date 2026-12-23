import { describe, expect, it } from "vitest";

import { checkerCounts, OPENING_COUNTS } from "../../test/builders/board";
import {
  BOARD_FIXTURE_FORMAT,
  BOARD_FIXTURE_VERSION,
  formatFixtureIssue,
  isFixtureId,
  parseBoardFixtures,
} from "./board-fixtures";
import { CENTERED_CUBE, NO_DICE } from "./dice-and-cube";

type Json = Readonly<Record<string, unknown>>;

const opening = checkerCounts(OPENING_COUNTS);

function fixture(fields: Json = {}): Json {
  return {
    id: "opening",
    description: "The starting position.",
    checkers: { white: opening, black: opening },
    ...fields,
  };
}

function file(fixtures: readonly unknown[], fields: Json = {}): Json {
  return {
    format: BOARD_FIXTURE_FORMAT,
    version: BOARD_FIXTURE_VERSION,
    fixtures,
    ...fields,
  };
}

function parseOne(fields: Json = {}) {
  const result = parseBoardFixtures(file([fixture(fields)]));
  if (!result.ok) {
    throw new Error(
      `Expected the fixture to parse: ${formatFixtureIssue(result.issue)}`,
    );
  }
  const [parsed] = result.fixtures;
  if (parsed === undefined) {
    throw new Error("Expected one fixture.");
  }
  return parsed;
}

describe("parseBoardFixtures: valid files", () => {
  it("reads the id, the description and the position", () => {
    const parsed = parseOne();

    expect(parsed.id).toBe("opening");
    expect(parsed.description).toBe("The starting position.");
    expect(parsed.position).toEqual({ white: opening, black: opening });
  });

  it("shows no dice and a centered cube when the fixture has neither", () => {
    const parsed = parseOne();

    expect(parsed.dice).toBe(NO_DICE);
    expect(parsed.cube).toBe(CENTERED_CUBE);
  });

  it("reads the dice and the cube when the fixture has them", () => {
    const parsed = parseOne({
      dice: { roller: "black", values: [6, 4] },
      cube: { value: 4, owner: "white" },
    });

    expect(parsed.dice).toEqual({ kind: "rolled", roller: "black", values: [6, 4] });
    expect(parsed.cube).toEqual({ value: 4, owner: "white" });
  });

  it("ignores fields the format does not define", () => {
    const result = parseBoardFixtures(
      file(
        [
          fixture({
            positionId: "4HPwATDgc/ABMA",
            plays: [["24/18", "13/11"]],
            checkers: { white: opening, black: opening, comment: "extra" },
          }),
        ],
        { note: "A stand-in.", generatedBy: "hand" },
      ),
    );

    expect(result.ok).toBe(true);
  });

  it("returns frozen values", () => {
    const result = parseBoardFixtures(
      file([fixture({ dice: { roller: "white", values: [3, 1] } })]),
    );
    if (!result.ok) {
      throw new Error(formatFixtureIssue(result.issue));
    }
    const [parsed] = result.fixtures;

    expect(Object.isFrozen(result.fixtures)).toBe(true);
    expect(Object.isFrozen(parsed)).toBe(true);
    expect(Object.isFrozen(parsed?.position)).toBe(true);
    expect(Object.isFrozen(parsed?.dice)).toBe(true);
    expect(parsed?.dice.kind === "rolled" && Object.isFrozen(parsed.dice.values)).toBe(
      true,
    );
  });

  it("keeps the fixtures in file order", () => {
    const result = parseBoardFixtures(
      file([fixture({ id: "first" }), fixture({ id: "second" })]),
    );

    expect(result.ok && result.fixtures.map((parsed) => parsed.id)).toEqual([
      "first",
      "second",
    ]);
  });
});

describe("parseBoardFixtures: invalid files", () => {
  const sharedPoint = {
    white: checkerCounts({ 6: 1 }),
    black: checkerCounts({ 19: 1 }),
  };

  it.each<[string, unknown, string, string]>([
    [
      "a file that is not an object",
      [],
      "fixture file",
      "expected an object, got an array",
    ],
    [
      "another format",
      file([fixture()], { format: "board" }),
      "format",
      'expected "backgammon-board-fixtures", got "board"',
    ],
    [
      "another version",
      file([fixture()], { version: 2 }),
      "version",
      "expected 1, got 2",
    ],
    [
      "fixtures that are not a list",
      file([], { fixtures: {} }),
      "fixtures",
      "expected an array of fixtures, got a value of type object",
    ],
    ["an empty fixture list", file([]), "fixtures", "expected at least one fixture"],
    [
      "a fixture that is not an object",
      file([42]),
      "fixtures[0]",
      "expected an object, got 42",
    ],
    [
      "an id that is not kebab-case",
      file([fixture({ id: "Opening Position" })]),
      "fixtures[0].id",
      'expected a kebab-case id such as "bear-off", got "Opening Position"',
    ],
    [
      "a missing description",
      file([fixture({ description: undefined })]),
      "fixtures[0].description",
      "expected a non-empty description, got nothing",
    ],
    [
      "a blank description",
      file([fixture({ description: "  " })]),
      "fixtures[0].description",
      'expected a non-empty description, got "  "',
    ],
    [
      "missing checkers",
      file([fixture({ checkers: undefined })]),
      "fixtures[0].checkers",
      "expected an object, got nothing",
    ],
    [
      "a side without a list of counts",
      file([fixture({ checkers: { black: opening } })]),
      "fixtures[0].checkers.white",
      "expected an array of checker counts, got nothing",
    ],
    [
      "a side with 25 counts",
      file([fixture({ checkers: { white: opening.slice(1), black: opening } })]),
      "fixtures[0].checkers.white",
      "expected 26 checker counts (pip numbers 0 to 25), got 25",
    ],
    [
      "a negative count",
      file([
        fixture({
          checkers: {
            white: opening,
            black: checkerCounts({ ...OPENING_COUNTS, 13: -1 }),
          },
        }),
      ]),
      "fixtures[0].checkers.black[13]",
      "expected a non-negative integer, got -1",
    ],
    [
      "a point held by both sides",
      file([fixture({ checkers: sharedPoint })]),
      "fixtures[0].checkers.white[6]",
      "white's point 6 is black's point 19, and both sides have checkers on it",
    ],
    [
      "dice that are not an object",
      file([fixture({ dice: "6-4" })]),
      "fixtures[0].dice",
      'expected an object, got "6-4"',
    ],
    [
      "an unknown roller",
      file([fixture({ dice: { roller: "red", values: [6, 4] } })]),
      "fixtures[0].dice.roller",
      'expected "white" or "black", got "red"',
    ],
    [
      "dice without values",
      file([fixture({ dice: { roller: "white" } })]),
      "fixtures[0].dice.values",
      "expected a pair of die values, got nothing",
    ],
    [
      "three dice",
      file([fixture({ dice: { roller: "white", values: [6, 4, 2] } })]),
      "fixtures[0].dice.values",
      "expected 2 die values, got 3",
    ],
    [
      "a first die of 0",
      file([fixture({ dice: { roller: "white", values: [0, 4] } })]),
      "fixtures[0].dice.values[0]",
      "expected a die value from 1 to 6, got 0",
    ],
    [
      "a second die of 7",
      file([fixture({ dice: { roller: "white", values: [6, 7] } })]),
      "fixtures[0].dice.values[1]",
      "expected a die value from 1 to 6, got 7",
    ],
    [
      "a cube that is not an object",
      file([fixture({ cube: 2 })]),
      "fixtures[0].cube",
      "expected an object, got 2",
    ],
    [
      "a cube value that is not a power of two",
      file([fixture({ cube: { value: 3, owner: "white" } })]),
      "fixtures[0].cube.value",
      "expected a power of two (1, 2, 4 and so on), got 3",
    ],
    [
      "an unknown cube owner",
      file([fixture({ cube: { value: 1, owner: "centre" } })]),
      "fixtures[0].cube.owner",
      'expected "center", "white" or "black", got "centre"',
    ],
    [
      "two fixtures with one id",
      file([fixture(), fixture()]),
      "fixtures[1].id",
      'duplicate id "opening", already used by fixtures[0]',
    ],
  ])("rejects %s and names the field", (_case, document, path, message) => {
    expect(parseBoardFixtures(document)).toEqual({
      ok: false,
      issue: { path, message },
    });
  });

  it("lets an unexpected error propagate instead of reporting it as an issue", () => {
    const hostile = {
      get format(): never {
        throw new TypeError("unreadable");
      },
    };

    expect(() => parseBoardFixtures(hostile)).toThrow(TypeError);
  });
});

describe("isFixtureId", () => {
  it.each(["opening", "bear-off", "tall-stack-11", "a1"])("accepts %s", (value) => {
    expect(isFixtureId(value)).toBe(true);
  });

  it.each([["Opening"], ["bear_off"], ["-off"], ["off-"], ["bear--off"], [""], [7]])(
    "rejects %o",
    (value) => {
      expect(isFixtureId(value)).toBe(false);
    },
  );
});

describe("formatFixtureIssue", () => {
  it("puts the path before the message", () => {
    expect(
      formatFixtureIssue({ path: "fixtures[0].id", message: "expected an id" }),
    ).toBe("fixtures[0].id: expected an id");
  });
});
