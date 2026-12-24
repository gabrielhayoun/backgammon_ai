import { describe, expect, it } from "vitest";

import { COLOR_TOKENS } from "../../domain/theme";
import { BOARD_COLORS, CHECKER_COLORS, DIE_COLORS } from "./board-colors";
import { colorClassIssues } from "../../test/color-classes";

// The board's own sources as text, tests excluded, to look for colour literals.
const boardSources = Object.entries(
  import.meta.glob<string>("./*.{ts,tsx}", {
    query: "?raw",
    import: "default",
    eager: true,
  }),
).filter(([path]) => !/\.test\.tsx?$/.test(path));

const COLOUR_LITERALS: readonly RegExp[] = [
  /#[0-9a-f]{3,8}\b/i,
  /\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\(/i,
  /\bcurrentColor\b/,
  /\b(?:fill|stroke|color|stopColor|floodColor)="(?!none")/,
];

function allClasses(value: unknown): readonly string[] {
  if (typeof value === "string") {
    return [value];
  }
  if (typeof value === "object" && value !== null) {
    return Object.values(value).flatMap(allClasses);
  }
  return [];
}

describe("the board's colour classes", () => {
  const classes = allClasses([BOARD_COLORS, CHECKER_COLORS, DIE_COLORS]);

  it("are all Tailwind colours of theme tokens", () => {
    expect(classes.flatMap(colorClassIssues)).toEqual([]);
  });

  it("cover every colour of the checkers and the dice, for both sides", () => {
    const tokens = new Set(
      COLOR_TOKENS.filter((token) => ["checkers", "dice"].includes(token.group)).map(
        (token) => token.tailwindColor,
      ),
    );
    const used = new Set(classes.map((name) => name.replace(/^(?:fill|stroke)-/, "")));

    expect([...tokens].filter((token) => !used.has(token))).toEqual([]);
  });
});

describe("the board's sources", () => {
  it("are found", () => {
    expect(boardSources.map(([path]) => path)).toContain("./Board.tsx");
  });

  it.each(boardSources)("%s holds no literal colour", (_path, source) => {
    for (const literal of COLOUR_LITERALS) {
      expect(source).not.toMatch(literal);
    }
  });
});
