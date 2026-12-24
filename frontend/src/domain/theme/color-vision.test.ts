import fc from "fast-check";
import { describe, expect, it } from "vitest";

import { buildThemeInput } from "../../test/builders/theme";
import { hexColorArb, themeArb } from "../../test/arbitraries/theme";
import {
  COLOR_VISIONS,
  type ColorVision,
  simulateColor,
  simulateTheme,
} from "./color-vision";
import { relativeLuminance } from "./contrast";
import { toHexColor } from "./hex-color";
import { parseTheme, parseThemeOrThrow, type ThemeV1 } from "./theme-schema";
import { COLOR_TOKENS } from "./theme-tokens";

// Reference values, computed apart from the code with the same published matrices
// (Machado, Oliveira and Fernandes, 2009, severity 1.0, applied to linear sRGB) and the
// WCAG luminance, in a short script that rounds each channel to the nearest byte.
const KNOWN: readonly (readonly [string, Readonly<Record<ColorVision, string>>])[] = [
  [
    "#ff0000",
    {
      protanopia: "#6d5f00",
      deuteranopia: "#a39000",
      tritanopia: "#ff000f",
      greyscale: "#7f7f7f",
    },
  ],
  [
    "#00ff00",
    {
      protanopia: "#ffe500",
      deuteranopia: "#efd63a",
      tritanopia: "#00f7d9",
      greyscale: "#dcdcdc",
    },
  ],
  [
    "#0000ff",
    {
      protanopia: "#0059ff",
      deuteranopia: "#003dfb",
      tritanopia: "#006b96",
      greyscale: "#4c4c4c",
    },
  ],
  [
    "#ffff00",
    {
      protanopia: "#fff400",
      deuteranopia: "#fffa31",
      tritanopia: "#ffeed9",
      greyscale: "#f7f7f7",
    },
  ],
  [
    "#e69f00",
    {
      protanopia: "#b9a200",
      deuteranopia: "#cab411",
      tritanopia: "#fb8c87",
      greyscale: "#adadad",
    },
  ],
  [
    "#0072b2",
    {
      protanopia: "#5375b5",
      deuteranopia: "#3b67b1",
      tritanopia: "#008289",
      greyscale: "#6d6d6d",
    },
  ],
  [
    "#3a7d52",
    {
      protanopia: "#7d744f",
      deuteranopia: "#736d55",
      tritanopia: "#297c72",
      greyscale: "#707070",
    },
  ],
];

const KNOWN_CASES = KNOWN.flatMap(([color, results]) =>
  COLOR_VISIONS.map((vision) => [color, vision, results[vision]] as const),
);

const GREYS = ["#000000", "#808080", "#ffffff", "#1a1a1a", "#d9d9d9"] as const;

describe("COLOR_VISIONS", () => {
  it("lists the three dichromacies and greyscale", () => {
    expect(COLOR_VISIONS).toEqual([
      "protanopia",
      "deuteranopia",
      "tritanopia",
      "greyscale",
    ]);
  });
});

describe("simulateColor", () => {
  it.each(KNOWN_CASES)("shows %s under %s as %s", (color, vision, expected) => {
    expect(simulateColor(toHexColor(color), vision)).toBe(expected);
  });

  it.each(
    GREYS.flatMap((grey) => COLOR_VISIONS.map((vision) => [grey, vision] as const)),
  )("keeps %s as it is under %s", (grey, vision) => {
    expect(simulateColor(toHexColor(grey), vision)).toBe(grey);
  });

  it("turns any colour into a grey under greyscale, of the same luminance", () => {
    fc.assert(
      fc.property(hexColorArb, (color) => {
        const grey = simulateColor(color, "greyscale");

        expect(grey.slice(1, 3)).toBe(grey.slice(3, 5));
        expect(grey.slice(3, 5)).toBe(grey.slice(5, 7));
        expect(
          Math.abs(relativeLuminance(grey) - relativeLuminance(color)),
        ).toBeLessThan(0.005);
      }),
    );
  });
});

function backgroundColours(theme: ThemeV1): readonly string[] {
  const { background } = theme;
  switch (background.kind) {
    case "solid":
    case "image":
      return [background.color];
    case "gradient":
      return background.stops;
    case "pattern":
      return [background.color, background.ink];
  }
}

describe("simulateTheme", () => {
  const theme = parseThemeOrThrow(buildThemeInput(), "the test theme");

  it.each(COLOR_VISIONS)("maps every colour token under %s", (vision) => {
    const simulated = simulateTheme(theme, vision);

    for (const token of COLOR_TOKENS) {
      expect(token.read(simulated), token.id).toBe(
        simulateColor(token.read(theme), vision),
      );
    }
  });

  it.each([
    ["a solid", { kind: "solid", color: "#336699" }],
    [
      "a gradient",
      { kind: "gradient", angle: 45, stops: ["#336699", "#996633", "#ff0000"] },
    ],
    [
      "a pattern",
      { kind: "pattern", pattern: "grid", color: "#336699", ink: "#ff0000", size: 12 },
    ],
    ["an image", { kind: "image", image: "felt", color: "#336699" }],
  ] as const)(
    "maps the colours of %s background and keeps the rest",
    (_name, background) => {
      const themed = parseThemeOrThrow({ ...buildThemeInput(), background }, "a theme");

      const simulated = simulateTheme(themed, "deuteranopia");

      expect(simulated.background.kind).toBe(background.kind);
      expect(backgroundColours(simulated)).toEqual(
        backgroundColours(themed).map((color) =>
          simulateColor(toHexColor(color), "deuteranopia"),
        ),
      );
      expect(simulated.background).toMatchObject(
        Object.fromEntries(
          Object.entries(themed.background).filter(
            ([key]) => !["color", "ink", "stops"].includes(key),
          ),
        ),
      );
    },
  );

  it("keeps the name, the version and the marker shapes", () => {
    const marked = parseThemeOrThrow(
      {
        ...buildThemeInput(),
        checkers: {
          white: {
            fill: "#fafafa",
            edge: "#222222",
            marker: { shape: "dot", color: "#222222" },
          },
          black: {
            fill: "#1b1b1b",
            edge: "#e5e5e5",
            marker: { shape: "cross", color: "#e5e5e5" },
          },
        },
      },
      "a marked theme",
    );

    const simulated = simulateTheme(marked, "tritanopia");

    expect(simulated.name).toBe(marked.name);
    expect(simulated.version).toBe(1);
    expect(simulated.checkers.white.marker.shape).toBe("dot");
    expect(simulated.checkers.black.marker.shape).toBe("cross");
  });

  it("leaves the theme it was given as it was", () => {
    const before = JSON.stringify(theme);

    simulateTheme(theme, "protanopia");

    expect(JSON.stringify(theme)).toBe(before);
  });

  it("always gives a valid theme", () => {
    fc.assert(
      fc.property(themeArb, fc.constantFrom(...COLOR_VISIONS), (themed, vision) => {
        expect(parseTheme(simulateTheme(themed, vision)).ok).toBe(true);
      }),
    );
  });
});
