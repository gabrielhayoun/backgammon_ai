import { describe, expect, it } from "vitest";

import { buildThemeInput } from "../../test/builders/theme";
import { getThemePreset, THEME_PRESET_IDS } from "./theme-presets";
import { parseThemeOrThrow } from "./theme-schema";
import {
  parseThemeChoice,
  resolveThemeChoice,
  SYSTEM_THEME_CHOICE,
  type ThemeChoice,
} from "./theme-choice";

const CUSTOM_THEME = parseThemeOrThrow(buildThemeInput(), "the test theme");

describe("parseThemeChoice", () => {
  it.each<readonly [string, unknown, ThemeChoice]>([
    ["the system's default", { kind: "system" }, { kind: "system" }],
    ["the player's own theme", { kind: "custom" }, { kind: "custom" }],
    ...THEME_PRESET_IDS.map(
      (id) =>
        [`the ${id} preset`, { kind: "preset", id }, { kind: "preset", id }] as const,
    ),
  ])("reads %s", (_name, input, expected) => {
    expect(parseThemeChoice(input)).toEqual(expected);
  });

  it.each<readonly [string, unknown]>([
    ["a missing value", undefined],
    ["null", null],
    ["a string", "midnight"],
    ["an array", []],
    ["an unknown kind", { kind: "random" }],
    ["a preset that does not exist", { kind: "preset", id: "gone" }],
    ["a preset without an id", { kind: "preset" }],
    ["a system choice with a stray field", { kind: "system", id: "midnight" }],
    ["a custom choice with a theme inside", { kind: "custom", theme: {} }],
  ])("refuses %s", (_name, input) => {
    expect(parseThemeChoice(input)).toBeUndefined();
  });
});

describe("resolveThemeChoice", () => {
  it.each([
    ["light", "classic-tournament"],
    ["dark", "midnight"],
  ] as const)(
    "follows the system's %s setting for the system choice",
    (scheme, presetId) => {
      expect(resolveThemeChoice(SYSTEM_THEME_CHOICE, null, scheme)).toBe(
        getThemePreset(presetId).theme,
      );
    },
  );

  it.each(THEME_PRESET_IDS)("gives the %s preset whatever the system says", (id) => {
    const choice: ThemeChoice = { kind: "preset", id };

    expect(resolveThemeChoice(choice, null, "light")).toBe(getThemePreset(id).theme);
    expect(resolveThemeChoice(choice, CUSTOM_THEME, "dark")).toBe(
      getThemePreset(id).theme,
    );
  });

  it("gives the player's saved theme for the custom choice", () => {
    expect(resolveThemeChoice({ kind: "custom" }, CUSTOM_THEME, "dark")).toBe(
      CUSTOM_THEME,
    );
  });

  it("falls back to the system's default for a custom choice with no saved theme", () => {
    expect(resolveThemeChoice({ kind: "custom" }, null, "dark")).toBe(
      getThemePreset("midnight").theme,
    );
  });
});
