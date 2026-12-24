import { describe, expect, it } from "vitest";

import { buildThemeInput } from "../../test/builders/theme";
import { removeAt, replaceAt } from "../../test/json";
import {
  BACKGROUND_IMAGES,
  BACKGROUND_PATTERNS,
  formatThemeIssue,
  InvalidThemeError,
  isBackgroundKind,
  parseTheme,
  parseThemeOrThrow,
  type ThemeIssue,
  type ThemeParseResult,
} from "./theme-schema";

function issuesOf(result: ThemeParseResult): readonly ThemeIssue[] {
  return result.ok ? [] : result.issues;
}

function withBackground(background: unknown): unknown {
  return replaceAt(buildThemeInput(), ["background"], background);
}

describe("parseTheme on a valid theme", () => {
  it("accepts the theme and returns it as data", () => {
    const result = parseTheme(buildThemeInput());

    expect(result).toEqual({ ok: true, theme: buildThemeInput() });
  });

  it("stores colours in lower case", () => {
    const result = parseTheme(replaceAt(buildThemeInput(), ["ui", "text"], "#ABCDEF"));

    expect(result.ok && result.theme.ui.text).toBe("#abcdef");
  });

  it("trims the name", () => {
    const result = parseTheme(replaceAt(buildThemeInput(), ["name"], "  Felt  "));

    expect(result.ok && result.theme.name).toBe("Felt");
  });

  it("returns a theme that is frozen all the way down", () => {
    const result = parseTheme(
      withBackground({ kind: "gradient", angle: 90, stops: ["#000000", "#ffffff"] }),
    );

    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(Object.isFrozen(result.theme)).toBe(true);
      expect(Object.isFrozen(result.theme.checkers.white.marker)).toBe(true);
      expect(Object.isFrozen(result.theme.background)).toBe(true);
      expect(result.theme.background.kind === "gradient").toBe(true);
      if (result.theme.background.kind === "gradient") {
        expect(Object.isFrozen(result.theme.background.stops)).toBe(true);
      }
    }
  });
});

describe("parseTheme on a malformed theme", () => {
  it.each([
    ["a string", "hello", 'expected an object, got "hello"'],
    ["a number", 42, "expected an object, got 42"],
    ["null", null, "expected an object, got null"],
    ["an array", [], "expected an object, got an array"],
  ])("rejects %s at the root", (_kind, input, message) => {
    expect(issuesOf(parseTheme(input))).toEqual([{ path: "theme", message }]);
  });

  it("names an unknown field at the top level", () => {
    const input = { ...buildThemeInput(), glow: "#ffffff" };

    expect(issuesOf(parseTheme(input))).toEqual([
      { path: "glow", message: "is not a ThemeV1 field" },
    ]);
  });

  it("names every unknown field of a nested object", () => {
    const input = replaceAt(buildThemeInput(), ["ui"], {
      ...buildThemeInput().ui,
      glow: "#ffffff",
      shadow: "#000000",
    });

    expect(issuesOf(parseTheme(input))).toEqual([
      { path: "ui.glow", message: "is not a ThemeV1 field" },
      { path: "ui.shadow", message: "is not a ThemeV1 field" },
    ]);
  });

  it.each([
    [["ui", "text"], "ui.text"],
    [["checkers", "black", "marker", "color"], "checkers.black.marker.color"],
    [["dice"], "dice"],
    [["background"], "background"],
    [["name"], "name"],
  ])("reports the missing field %j as %s", (path, expected) => {
    expect(issuesOf(parseTheme(removeAt(buildThemeInput(), path)))).toEqual([
      { path: expected, message: "is missing" },
    ]);
  });

  it("names a colour group that is not an object", () => {
    const input = replaceAt(buildThemeInput(), ["points"], "#ffffff");

    expect(issuesOf(parseTheme(input))).toEqual([
      { path: "points", message: 'expected an object, got "#ffffff"' },
    ]);
  });

  it("names the colour field that is not a hex colour", () => {
    const input = replaceAt(buildThemeInput(), ["checkers", "white", "fill"], "white");

    expect(issuesOf(parseTheme(input))).toEqual([
      {
        path: "checkers.white.fill",
        message: 'expected a hex colour such as #1a2b3c, got "white"',
      },
    ]);
  });

  it("reports every faulty field, not only the first", () => {
    const input = replaceAt(
      replaceAt(buildThemeInput(), ["ui", "text"], "black"),
      ["cube", "edge"],
      "#000",
    );

    expect(issuesOf(parseTheme(input)).map((issue) => issue.path)).toEqual([
      "ui.text",
      "cube.edge",
    ]);
  });

  it.each([
    [2, "expected version 1, got 2"],
    ["1", 'expected version 1, got "1"'],
  ])("rejects version %j", (version, message) => {
    const input = replaceAt(buildThemeInput(), ["version"], version);

    expect(issuesOf(parseTheme(input))).toEqual([{ path: "version", message }]);
  });

  it("reports a missing version", () => {
    expect(issuesOf(parseTheme(removeAt(buildThemeInput(), ["version"])))).toEqual([
      { path: "version", message: "is missing" },
    ]);
  });

  it.each([
    ["an empty name", "", '""'],
    ["a name of spaces", "   ", '""'],
    ["a 41-character name", "x".repeat(41), JSON.stringify("x".repeat(41))],
    ["a number", 7, "7"],
  ])("rejects %s", (_kind, name, found) => {
    const input = replaceAt(buildThemeInput(), ["name"], name);

    expect(issuesOf(parseTheme(input))).toEqual([
      { path: "name", message: `expected a name of 1 to 40 characters, got ${found}` },
    ]);
  });

  it("accepts a 40-character name", () => {
    const input = replaceAt(buildThemeInput(), ["name"], "x".repeat(40));

    expect(parseTheme(input).ok).toBe(true);
  });
});

describe("parseTheme on backgrounds", () => {
  it.each([
    { kind: "solid", color: "#123456" },
    { kind: "gradient", angle: 0, stops: ["#000000", "#ffffff"] },
    {
      kind: "gradient",
      angle: 359,
      stops: ["#000000", "#333333", "#666666", "#999999", "#ffffff"],
    },
    ...BACKGROUND_PATTERNS.map((pattern) => ({
      kind: "pattern",
      pattern,
      color: "#eeeeee",
      ink: "#cccccc",
      size: 4,
    })),
    { kind: "pattern", pattern: "dots", color: "#eeeeee", ink: "#cccccc", size: 64 },
    ...BACKGROUND_IMAGES.map((image) => ({ kind: "image", image, color: "#1f4d33" })),
  ])("accepts %j", (background) => {
    const result = parseTheme(withBackground(background));

    expect(result.ok && result.theme.background).toEqual(background);
  });

  it.each([
    [
      "one stop",
      { kind: "gradient", angle: 90, stops: ["#000000"] },
      "background.stops",
      "expected 2 to 5 colours, got 1",
    ],
    [
      "six stops",
      { kind: "gradient", angle: 90, stops: Array<string>(6).fill("#000000") },
      "background.stops",
      "expected 2 to 5 colours, got 6",
    ],
    [
      "stops that are not a list",
      { kind: "gradient", angle: 90, stops: "#000000" },
      "background.stops",
      'expected 2 to 5 colours, got "#000000"',
    ],
    [
      "a faulty stop",
      { kind: "gradient", angle: 90, stops: ["#000000", "blue"] },
      "background.stops[1]",
      'expected a hex colour such as #1a2b3c, got "blue"',
    ],
    [
      "an angle of 360",
      { kind: "gradient", angle: 360, stops: ["#000000", "#ffffff"] },
      "background.angle",
      "expected a whole number of degrees from 0 to 359, got 360",
    ],
    [
      "a negative angle",
      { kind: "gradient", angle: -1, stops: ["#000000", "#ffffff"] },
      "background.angle",
      "expected a whole number of degrees from 0 to 359, got -1",
    ],
    [
      "a fractional angle",
      { kind: "gradient", angle: 12.5, stops: ["#000000", "#ffffff"] },
      "background.angle",
      "expected a whole number of degrees from 0 to 359, got 12.5",
    ],
    [
      "a pattern size of 3",
      { kind: "pattern", pattern: "grid", color: "#eeeeee", ink: "#cccccc", size: 3 },
      "background.size",
      "expected a whole number of pixels from 4 to 64, got 3",
    ],
    [
      "a pattern size of 65",
      { kind: "pattern", pattern: "grid", color: "#eeeeee", ink: "#cccccc", size: 65 },
      "background.size",
      "expected a whole number of pixels from 4 to 64, got 65",
    ],
    [
      "an unknown pattern",
      { kind: "pattern", pattern: "waves", color: "#eeeeee", ink: "#cccccc", size: 8 },
      "background.pattern",
      'expected one of dots, grid, stripes, got "waves"',
    ],
    [
      "an unknown texture",
      { kind: "image", image: "marble", color: "#1f4d33" },
      "background.image",
      'expected one of felt, walnut, got "marble"',
    ],
    [
      "an unknown kind",
      { kind: "video", color: "#000000" },
      "background.kind",
      'expected one of solid, gradient, pattern, image, got "video"',
    ],
    ["a missing kind", { color: "#000000" }, "background.kind", "is missing"],
    [
      "a background that is not an object",
      "#000000",
      "background",
      'expected an object, got "#000000"',
    ],
    [
      "a field of another kind",
      { kind: "solid", color: "#000000", angle: 90 },
      "background.angle",
      "is not a ThemeV1 field",
    ],
  ])("rejects %s at its field", (_case, background, path, message) => {
    expect(issuesOf(parseTheme(withBackground(background)))).toEqual([
      { path, message },
    ]);
  });
});

describe("parseTheme on checker markers", () => {
  it("accepts every marker shape", () => {
    for (const shape of ["none", "dot", "ring", "cross", "diamond"]) {
      const input = replaceAt(
        buildThemeInput(),
        ["checkers", "white", "marker", "shape"],
        shape,
      );

      expect(parseTheme(input).ok).toBe(true);
    }
  });

  it("rejects an unknown marker shape", () => {
    const input = replaceAt(
      buildThemeInput(),
      ["checkers", "black", "marker", "shape"],
      "star",
    );

    expect(issuesOf(parseTheme(input))).toEqual([
      {
        path: "checkers.black.marker.shape",
        message: 'expected one of none, dot, ring, cross, diamond, got "star"',
      },
    ]);
  });
});

describe("formatThemeIssue", () => {
  it("prints the path, then the message", () => {
    expect(
      formatThemeIssue({ path: "checkers.white.fill", message: "is missing" }),
    ).toBe("checkers.white.fill: is missing");
  });
});

describe("parseThemeOrThrow", () => {
  it("returns a valid theme", () => {
    expect(parseThemeOrThrow(buildThemeInput(), "the test theme")).toEqual(
      buildThemeInput(),
    );
  });

  it("throws an InvalidThemeError that names the source and every faulty field", () => {
    const input = replaceAt(
      removeAt(buildThemeInput(), ["cube"]),
      ["ui", "text"],
      "ink",
    );

    let thrown: unknown;
    try {
      parseThemeOrThrow(input, "preset midnight");
    } catch (error) {
      thrown = error;
    }

    expect(thrown).toBeInstanceOf(InvalidThemeError);
    expect(thrown).toMatchObject({
      name: "InvalidThemeError",
      source: "preset midnight",
      issues: [
        {
          path: "ui.text",
          message: 'expected a hex colour such as #1a2b3c, got "ink"',
        },
        { path: "cube", message: "is missing" },
      ],
      message:
        'preset midnight is not a valid ThemeV1: ui.text: expected a hex colour such as #1a2b3c, got "ink"; cube: is missing',
    });
  });
});

describe("isBackgroundKind", () => {
  it.each(["solid", "gradient", "pattern", "image"])("accepts %s", (kind) => {
    expect(isBackgroundKind(kind)).toBe(true);
  });

  it.each(["", "Solid", "texture", "constructor", 1, null, undefined])(
    "refuses %j",
    (value) => {
      expect(isBackgroundKind(value)).toBe(false);
    },
  );
});
