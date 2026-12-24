import { describe, expect, it } from "vitest";

import { buildThemeInput } from "../../test/builders/theme";
import { replaceAt } from "../../test/json";
import { contrastRatio } from "./contrast";
import { toHexColor } from "./hex-color";
import {
  checkThemeContrast,
  type ContrastCheck,
  CONTRAST_MINIMUMS,
} from "./theme-contrast";
import { parseTheme, type ThemeV1 } from "./theme-schema";

type Change = readonly [path: readonly string[], value: unknown];

function themeWith(...changes: readonly Change[]): ThemeV1 {
  const input = changes.reduce<unknown>(
    (current, [path, value]) => replaceAt(current, path, value),
    buildThemeInput(),
  );
  const result = parseTheme(input);
  if (!result.ok) {
    throw new Error(`Invalid test theme: ${JSON.stringify(result.issues)}`);
  }
  return result.theme;
}

function checkNamed(checks: readonly ContrastCheck[], id: string): ContrastCheck {
  const check = checks.find((candidate) => candidate.id === id);
  if (check === undefined) {
    throw new Error(`No check named ${id}.`);
  }
  return check;
}

const ratio = (a: string, b: string): number =>
  contrastRatio(toHexColor(a), toHexColor(b));

describe("CONTRAST_MINIMUMS", () => {
  it("asks 4.5:1 of text and 3:1 of graphics at the standard level, 7:1 when enhanced", () => {
    expect(CONTRAST_MINIMUMS).toEqual({
      standard: { text: 4.5, graphic: 3 },
      enhanced: { text: 7, graphic: 7 },
    });
  });
});

describe("checkThemeContrast", () => {
  it("passes every check of the test theme at the standard level", () => {
    const failing = checkThemeContrast(themeWith(), "standard").filter(
      (check) => !check.passes,
    );

    expect(failing).toEqual([]);
  });

  it("runs 26 checks with unique ids when no side carries a marker", () => {
    const checks = checkThemeContrast(themeWith(), "standard");

    expect(checks).toHaveLength(26);
    expect(new Set(checks.map((check) => check.id)).size).toBe(26);
    expect(checks.filter((check) => check.category === "text")).toHaveLength(6);
  });

  it("reports a failing text pair with its tokens, ratio and minimum", () => {
    const theme = themeWith([["ui", "textMuted"], "#eeeeee"]);

    expect(checkNamed(checkThemeContrast(theme, "standard"), "ui-text-muted")).toEqual({
      id: "ui-text-muted",
      category: "text",
      description: "Muted UI text on surfaces",
      foreground: ["ui.textMuted"],
      background: "ui.surface",
      ratio: ratio("#eeeeee", "#ffffff"),
      minimum: 4.5,
      passes: false,
    });
  });

  it("uses 7:1 for text and graphics at the enhanced level", () => {
    const checks = checkThemeContrast(themeWith(), "enhanced");

    expect(checkNamed(checks, "ui-text").minimum).toBe(7);
    expect(checkNamed(checks, "odd-points").minimum).toBe(7);
  });

  it("lets a checker's rim make it visible where its fill is not", () => {
    const theme = themeWith(
      [["checkers", "white", "fill"], "#7a1f1f"],
      [["checkers", "white", "edge"], "#ffffff"],
    );
    const check = checkNamed(
      checkThemeContrast(theme, "standard"),
      "white-checkers-on-odd-points",
    );

    expect(check.foreground).toEqual(["checkers.white.fill", "checkers.white.edge"]);
    expect(check.background).toBe("points.odd");
    expect(check.ratio).toBe(ratio("#ffffff", "#7a1f1f"));
    expect(check.passes).toBe(true);
  });

  it("fails a checker whose fill and rim both blend into a surface", () => {
    const theme = themeWith(
      [["checkers", "black", "fill"], "#3f2a1d"],
      [["checkers", "black", "edge"], "#3f2a1d"],
    );
    const check = checkNamed(
      checkThemeContrast(theme, "standard"),
      "black-checkers-on-bar",
    );

    expect(check.ratio).toBe(1);
    expect(check.passes).toBe(false);
  });

  it.each([
    ["white-checkers-on-even-points", "points.even"],
    ["white-checkers-on-bed", "board.bed"],
    ["white-checkers-on-bar", "board.bar"],
    ["white-checkers-in-trays", "board.tray"],
    ["black-checkers-on-odd-points", "points.odd"],
  ])("checks %s against %s", (id, background) => {
    expect(checkNamed(checkThemeContrast(themeWith(), "standard"), id).background).toBe(
      background,
    );
  });

  it.each([
    ["white-dice", ["dice.white.face", "dice.white.edge"], "board.bed"],
    ["black-dice", ["dice.black.face", "dice.black.edge"], "board.bed"],
    ["cube", ["cube.face", "cube.edge"], "board.tray"],
    ["white-dice-pips", ["dice.white.pip"], "dice.white.face"],
    ["cube-value", ["cube.text"], "cube.face"],
    ["ui-on-accent", ["ui.onAccent"], "ui.accent"],
    ["ui-accent", ["ui.accent"], "ui.surface"],
    ["ui-focus-on-surfaces", ["ui.focus"], "ui.surface"],
    ["ui-focus-on-board", ["ui.focus"], "board.bed"],
    ["even-points", ["points.even"], "board.bed"],
    ["highlight", ["board.highlight"], "board.bed"],
  ])("checks %s: %j against %s", (id, foreground, background) => {
    const check = checkNamed(checkThemeContrast(themeWith(), "standard"), id);

    expect(check.foreground).toEqual(foreground);
    expect(check.background).toBe(background);
  });

  describe("telling the sides apart", () => {
    const orange = [["checkers", "white", "fill"], "#e69f00"] as const;
    const blue = [["checkers", "black", "fill"], "#0072b2"] as const;

    it("fails when the fills are too close and neither side has a marker", () => {
      const check = checkNamed(
        checkThemeContrast(themeWith(orange, blue), "standard"),
        "sides-apart",
      );

      expect(check.foreground).toEqual(["checkers.white.fill"]);
      expect(check.background).toBe("checkers.black.fill");
      expect(check.ratio).toBe(ratio("#e69f00", "#0072b2"));
      expect(check.passes).toBe(false);
    });

    it("passes on different marker shapes, and checks each drawn marker", () => {
      const theme = themeWith(
        orange,
        blue,
        [["checkers", "white", "marker"], { shape: "dot", color: "#000000" }],
        [["checkers", "black", "marker"], { shape: "cross", color: "#ffffff" }],
      );
      const checks = checkThemeContrast(theme, "standard");

      expect(checkNamed(checks, "sides-apart").passes).toBe(true);
      expect(checkNamed(checks, "white-checker-markers")).toMatchObject({
        foreground: ["checkers.white.marker.color"],
        background: "checkers.white.fill",
        ratio: ratio("#000000", "#e69f00"),
        passes: true,
      });
      expect(checkNamed(checks, "black-checker-markers").passes).toBe(true);
      expect(checks).toHaveLength(28);
    });

    it("still fails when both sides carry the same shape", () => {
      const theme = themeWith(
        orange,
        blue,
        [["checkers", "white", "marker"], { shape: "dot", color: "#000000" }],
        [["checkers", "black", "marker"], { shape: "dot", color: "#ffffff" }],
      );

      expect(
        checkNamed(checkThemeContrast(theme, "standard"), "sides-apart").passes,
      ).toBe(false);
    });

    it("fails a marker that blends into its checker", () => {
      const theme = themeWith([
        ["checkers", "white", "marker"],
        { shape: "ring", color: "#fafafa" },
      ]);
      const checks = checkThemeContrast(theme, "standard");

      expect(checkNamed(checks, "white-checker-markers").passes).toBe(false);
      expect(checks.map((check) => check.id)).not.toContain("black-checker-markers");
    });
  });
});
