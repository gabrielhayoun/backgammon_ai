import { describe, expect, it } from "vitest";

import { buildThemeInput } from "../../test/builders/theme";
import { findStringPaths, readAt, replaceAt } from "../../test/json";
import { parseTheme, type ThemeV1 } from "./theme-schema";
import {
  BACKGROUND_CSS_VARIABLE,
  COLOR_TOKEN_GROUPS,
  COLOR_TOKENS,
  cssVariableOf,
  isColorTokenId,
  readColor,
} from "./theme-tokens";

function parsedTheme(): ThemeV1 {
  const result = parseTheme(buildThemeInput());
  if (!result.ok) {
    throw new Error("The test theme must be valid.");
  }
  return result.theme;
}

const HEX_VALUE = /^#[0-9a-f]{6}$/;

describe("COLOR_TOKENS", () => {
  it("lists the 29 colour tokens in a fixed order", () => {
    expect(COLOR_TOKENS.map((token) => token.id)).toEqual([
      "ui.surface",
      "ui.text",
      "ui.textMuted",
      "ui.accent",
      "ui.onAccent",
      "ui.border",
      "ui.focus",
      "board.frame",
      "board.bed",
      "board.bar",
      "board.tray",
      "board.highlight",
      "points.odd",
      "points.even",
      "checkers.white.fill",
      "checkers.white.edge",
      "checkers.white.marker.color",
      "checkers.black.fill",
      "checkers.black.edge",
      "checkers.black.marker.color",
      "dice.white.face",
      "dice.white.pip",
      "dice.white.edge",
      "dice.black.face",
      "dice.black.pip",
      "dice.black.edge",
      "cube.face",
      "cube.text",
      "cube.edge",
    ]);
  });

  it("covers every colour of a theme except the background", () => {
    const colourPaths = findStringPaths(
      JSON.parse(JSON.stringify(parsedTheme())),
      HEX_VALUE,
    )
      .filter((path) => path[0] !== "background")
      .map((path) => path.join("."));

    expect(colourPaths.toSorted()).toEqual(
      COLOR_TOKENS.map((token) => token.id).toSorted(),
    );
  });

  it("puts each token in the group its id starts with, in the order of the groups", () => {
    for (const token of COLOR_TOKENS) {
      expect(token.id.startsWith(`${token.group}.`)).toBe(true);
    }
    expect([...new Set(COLOR_TOKENS.map((token) => token.group))]).toEqual([
      ...COLOR_TOKEN_GROUPS,
    ]);
  });

  it.each([
    ["ui.surface", "--theme-ui-surface", "ui-surface"],
    ["ui.textMuted", "--theme-ui-text-muted", "ui-text-muted"],
    ["ui.onAccent", "--theme-ui-on-accent", "ui-on-accent"],
    ["points.odd", "--theme-points-odd", "points-odd"],
    [
      "checkers.white.marker.color",
      "--theme-checkers-white-marker-color",
      "checkers-white-marker-color",
    ],
    ["dice.black.pip", "--theme-dice-black-pip", "dice-black-pip"],
  ])("names %s %s in CSS and %s in Tailwind", (id, cssVariable, tailwindColor) => {
    const token = COLOR_TOKENS.find((candidate) => candidate.id === id);

    expect(token?.cssVariable).toBe(cssVariable);
    expect(token?.tailwindColor).toBe(tailwindColor);
  });

  it("gives every token its own CSS variable and Tailwind colour, in kebab case", () => {
    const variables = COLOR_TOKENS.map((token) => token.cssVariable);
    const colours = COLOR_TOKENS.map((token) => token.tailwindColor);

    expect(new Set(variables).size).toBe(COLOR_TOKENS.length);
    expect(new Set(colours).size).toBe(COLOR_TOKENS.length);
    for (const token of COLOR_TOKENS) {
      expect(token.cssVariable).toBe(`--theme-${token.tailwindColor}`);
      expect(token.tailwindColor).toMatch(/^[a-z]+(?:-[a-z]+)*$/);
    }
  });

  it("does not reuse the background's variable", () => {
    expect(COLOR_TOKENS.map((token) => token.cssVariable)).not.toContain(
      BACKGROUND_CSS_VARIABLE,
    );
    expect(BACKGROUND_CSS_VARIABLE).toBe("--theme-background");
  });

  it("describes every token in a sentence fragment", () => {
    for (const token of COLOR_TOKENS) {
      expect(token.description).toMatch(/^[A-Z].*[^.]$/);
    }
  });

  it.each(COLOR_TOKENS.map((token) => [token.id, token] as const))(
    "reads %s from the field its id names",
    (id, token) => {
      const theme = parsedTheme();

      expect(token.read(theme)).toBe(readAt(theme, id.split(".")));
    },
  );
});

describe("cssVariableOf", () => {
  it("gives the CSS variable of every token", () => {
    for (const token of COLOR_TOKENS) {
      expect(cssVariableOf(token.id)).toBe(token.cssVariable);
    }
  });
});

describe("readColor", () => {
  it("reads the same colour as the token's accessor", () => {
    const theme = parsedTheme();

    for (const token of COLOR_TOKENS) {
      expect(readColor(theme, token.id)).toBe(token.read(theme));
    }
  });
});

describe("isColorTokenId", () => {
  it("accepts every token id", () => {
    expect(COLOR_TOKENS.every((token) => isColorTokenId(token.id))).toBe(true);
  });

  it.each([
    "ui",
    "ui.text-muted",
    "background",
    "checkers.white.marker",
    "toString",
    7,
  ])("rejects %j", (value) => {
    expect(isColorTokenId(value)).toBe(false);
  });
});

describe("parseTheme on non-hex colours, token by token", () => {
  const notHex = ["white", "#fff", "#11223344", "rgb(0 0 0)"];

  it.each(
    COLOR_TOKENS.flatMap((token) => notHex.map((value) => [token.id, value] as const)),
  )("rejects %s set to %j and names that field", (id, value) => {
    const result = parseTheme(replaceAt(buildThemeInput(), id.split("."), value));

    expect(result.ok ? [] : result.issues).toEqual([
      {
        path: id,
        message: `expected a hex colour such as #1a2b3c, got ${JSON.stringify(value)}`,
      },
    ]);
  });
});
