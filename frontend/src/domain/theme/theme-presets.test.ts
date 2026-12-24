import { describe, expect, it } from "vitest";

import { checkThemeContrast } from "./theme-contrast";
import { colorSchemeOf } from "./theme-css";
import {
  defaultThemePreset,
  getThemePreset,
  isThemePresetId,
  THEME_PRESET_IDS,
  THEME_PRESETS,
} from "./theme-presets";
import { BACKGROUND_KINDS, parseTheme } from "./theme-schema";

const PRESET_CASES = THEME_PRESETS.map(
  (preset) => [preset.theme.name, preset] as const,
);

describe("THEME_PRESETS", () => {
  it("lists the six presets in display order", () => {
    expect(THEME_PRESETS.map((preset) => [preset.id, preset.theme.name])).toEqual([
      ["classic-tournament", "Classic Tournament"],
      ["walnut-and-brass", "Walnut & Brass"],
      ["midnight", "Midnight"],
      ["nordic-minimal", "Nordic Minimal"],
      ["colour-blind-safe", "Colour-blind Safe"],
      ["high-contrast", "High Contrast"],
    ]);
    expect(THEME_PRESET_IDS).toEqual(THEME_PRESETS.map((preset) => preset.id));
  });

  it.each(PRESET_CASES)("%s validates against ThemeV1 as JSON", (_name, preset) => {
    const result = parseTheme(JSON.parse(JSON.stringify(preset.theme)));

    expect(result).toEqual({ ok: true, theme: preset.theme });
  });

  it.each(PRESET_CASES)(
    "%s passes every contrast check of its level",
    (_name, preset) => {
      const failing = checkThemeContrast(preset.theme, preset.contrastLevel).filter(
        (check) => !check.passes,
      );

      expect(failing).toEqual([]);
    },
  );

  it("holds High Contrast to the enhanced level and the others to the standard one", () => {
    expect(THEME_PRESETS.map((preset) => preset.contrastLevel)).toEqual([
      "standard",
      "standard",
      "standard",
      "standard",
      "standard",
      "enhanced",
    ]);
  });

  it("uses every kind of background at least once", () => {
    const kinds = new Set(THEME_PRESETS.map((preset) => preset.theme.background.kind));

    expect([...kinds].toSorted()).toEqual([...BACKGROUND_KINDS].toSorted());
  });

  it("tells the sides apart by marker shape in Colour-blind Safe, on Okabe–Ito colours", () => {
    const { checkers } = getThemePreset("colour-blind-safe").theme;

    expect(checkers.white.fill).toBe("#e69f00");
    expect(checkers.black.fill).toBe("#0072b2");
    expect(checkers.white.marker.shape).not.toBe("none");
    expect(checkers.black.marker.shape).not.toBe("none");
    expect(checkers.white.marker.shape).not.toBe(checkers.black.marker.shape);
  });

  it("draws no markers in the other presets", () => {
    const shapes = THEME_PRESETS.filter(
      (preset) => preset.id !== "colour-blind-safe",
    ).flatMap((preset) => [
      preset.theme.checkers.white.marker.shape,
      preset.theme.checkers.black.marker.shape,
    ]);

    expect(new Set(shapes)).toEqual(new Set(["none"]));
  });

  it("makes Midnight and High Contrast dark, and the others light", () => {
    expect(THEME_PRESETS.map((preset) => colorSchemeOf(preset.theme))).toEqual([
      "light",
      "light",
      "dark",
      "light",
      "light",
      "dark",
    ]);
  });

  it("freezes every preset", () => {
    expect(Object.isFrozen(THEME_PRESETS)).toBe(true);
    for (const preset of THEME_PRESETS) {
      expect(Object.isFrozen(preset)).toBe(true);
      expect(Object.isFrozen(preset.theme)).toBe(true);
    }
  });
});

describe("getThemePreset", () => {
  it.each(THEME_PRESET_IDS)("finds %s", (id) => {
    expect(getThemePreset(id).id).toBe(id);
  });
});

describe("isThemePresetId", () => {
  it.each(THEME_PRESET_IDS)("accepts %s", (id) => {
    expect(isThemePresetId(id)).toBe(true);
  });

  it.each(["Midnight", "classic", "", "toString", null, 3])("rejects %j", (value) => {
    expect(isThemePresetId(value)).toBe(false);
  });
});

describe("defaultThemePreset", () => {
  it("is Classic Tournament for a light colour scheme", () => {
    expect(defaultThemePreset("light").id).toBe("classic-tournament");
  });

  it("is Midnight for a dark colour scheme", () => {
    expect(defaultThemePreset("dark").id).toBe("midnight");
  });
});
