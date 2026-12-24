import { describe, expect, it } from "vitest";

import { getThemePreset, THEME_PRESET_IDS } from "../../domain/theme";
import { BOARD_FIXTURES, boardFixture } from "../../fixtures/board-fixtures";
import { GOLDEN_FIXTURES } from "../../fixtures/golden-fixtures";
import {
  ALL,
  boardLabel,
  parsePlaygroundSelection,
  PLAYGROUND_FIXTURE_GROUPS,
  PLAYGROUND_FIXTURES,
  selectedFixtures,
  selectedPresets,
} from "./playground-selection";

// The selection with every default, as plain values (fixture ids are branded strings).
const DEFAULTS = {
  fixture: "opening",
  preset: "all",
  viewer: "white",
  homeSide: "right",
  notices: [],
};

describe("the playground's catalogue", () => {
  it("lists the drawing cases, then the engine goldens, each under its own key", () => {
    expect(PLAYGROUND_FIXTURE_GROUPS.map((group) => [group.key, group.label])).toEqual([
      ["drawing-cases", "Drawing cases"],
      ["goldens", "Engine goldens"],
    ]);
    expect(PLAYGROUND_FIXTURE_GROUPS[0]?.fixtures).toBe(BOARD_FIXTURES);
    expect(PLAYGROUND_FIXTURE_GROUPS[1]?.fixtures).toBe(GOLDEN_FIXTURES);
  });

  it("holds all 66 fixtures once each, so an id names one board", () => {
    const ids = PLAYGROUND_FIXTURES.map((fixture) => fixture.id);

    expect(ids).toHaveLength(66);
    expect(new Set(ids).size).toBe(ids.length);
    expect(ids.slice(0, 5)).toEqual([
      "opening",
      "bear-off",
      "on-the-bar",
      "tall-stack",
      "all-borne-off",
    ]);
  });

  it("keeps `all` and the group keys apart from every fixture id", () => {
    const ids = new Set<string>(PLAYGROUND_FIXTURES.map((fixture) => fixture.id));

    expect(
      [ALL, ...PLAYGROUND_FIXTURE_GROUPS.map((group) => group.key)].filter((value) =>
        ids.has(value),
      ),
    ).toEqual([]);
  });
});

describe("parsePlaygroundSelection", () => {
  it.each(["", "?", "?fixture=&preset=&viewer=&home="])(
    "takes the defaults, without a notice, from %j",
    (search) => {
      expect(parsePlaygroundSelection(search)).toEqual(DEFAULTS);
    },
  );

  it.each([
    ["?fixture=bear-off", { fixture: "bear-off" }],
    ["?fixture=hit-or-not", { fixture: "hit-or-not" }],
    ["?fixture=all", { fixture: "all" }],
    ["?fixture=drawing-cases", { fixture: "drawing-cases" }],
    ["?fixture=goldens", { fixture: "goldens" }],
    ["?preset=midnight", { preset: "midnight" }],
    ["?preset=all", { preset: "all" }],
    ["?viewer=black", { viewer: "black" }],
    ["?home=left", { homeSide: "left" }],
    [
      "?fixture=tall-stack&preset=high-contrast&viewer=black&home=left",
      {
        fixture: "tall-stack",
        preset: "high-contrast",
        viewer: "black",
        homeSide: "left",
      },
    ],
  ])("reads %s", (search, expected) => {
    expect(parsePlaygroundSelection(search)).toEqual({ ...DEFAULTS, ...expected });
  });

  it("reads a query with or without its question mark", () => {
    expect(parsePlaygroundSelection("preset=nordic-minimal")).toEqual(
      parsePlaygroundSelection("?preset=nordic-minimal"),
    );
  });

  it.each([
    ["?fixture=nope", { notices: ['Unknown fixture "nope": showing opening.'] }],
    ["?fixture=Opening", { notices: ['Unknown fixture "Opening": showing opening.'] }],
    ["?preset=dark", { notices: ['Unknown preset "dark": showing all presets.'] }],
    [
      "?viewer=red",
      { notices: ['Unknown viewer "red": showing White at the bottom.'] },
    ],
    [
      "?home=up",
      { notices: ['Unknown home side "up": showing the home side on the right.'] },
    ],
  ])("falls back to the default for %s, and says so", (search, expected) => {
    expect(parsePlaygroundSelection(search)).toEqual({ ...DEFAULTS, ...expected });
  });

  it("keeps the values it knows when others are unknown, with one notice each", () => {
    expect(
      parsePlaygroundSelection("?fixture=x&preset=midnight&viewer=y&home=left"),
    ).toEqual({
      fixture: "opening",
      preset: "midnight",
      viewer: "white",
      homeSide: "left",
      notices: [
        'Unknown fixture "x": showing opening.',
        'Unknown viewer "y": showing White at the bottom.',
      ],
    });
  });

  it("uses the first value of a repeated parameter", () => {
    expect(parsePlaygroundSelection("?preset=midnight&preset=nope")).toEqual({
      ...DEFAULTS,
      preset: "midnight",
    });
  });
});

describe("selectedFixtures and selectedPresets", () => {
  it("give the one fixture and the one preset chosen", () => {
    const selection = parsePlaygroundSelection("?fixture=bear-off&preset=midnight");

    expect(selectedFixtures(selection).map((fixture) => fixture.id)).toEqual([
      "bear-off",
    ]);
    expect(selectedPresets(selection)).toEqual([getThemePreset("midnight")]);
  });

  it("give every fixture and every preset, in catalogue and display order, for all", () => {
    const selection = parsePlaygroundSelection("?fixture=all&preset=all");

    expect(selectedFixtures(selection)).toEqual(PLAYGROUND_FIXTURES);
    expect(selectedPresets(selection).map((preset) => preset.id)).toEqual(
      THEME_PRESET_IDS,
    );
  });

  it.each([
    ["drawing-cases", BOARD_FIXTURES],
    ["goldens", GOLDEN_FIXTURES],
  ])("give the fixtures of the group %s, in file order", (key, fixtures) => {
    expect(selectedFixtures(parsePlaygroundSelection(`?fixture=${key}`))).toEqual(
      fixtures,
    );
  });
});

describe("boardLabel", () => {
  it("names a board after its fixture and its preset", () => {
    expect(
      boardLabel(boardFixture("bear-off"), getThemePreset("walnut-and-brass")),
    ).toBe("bear-off in Walnut & Brass");
  });
});
