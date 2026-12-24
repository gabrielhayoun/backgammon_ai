import fc from "fast-check";
import { describe, expect, it } from "vitest";

import {
  hexColorArb,
  nonHexStringArb,
  nonStringArb,
  themeArb,
} from "../../test/arbitraries/theme";
import { replaceAt } from "../../test/json";
import { contrastRatio, relativeLuminance } from "./contrast";
import { toHexColor } from "./hex-color";
import { checkThemeContrast, CONTRAST_LEVELS } from "./theme-contrast";
import { type BackgroundImageUrls, toCssVariables } from "./theme-css";
import { parseTheme } from "./theme-schema";
import { BACKGROUND_CSS_VARIABLE, COLOR_TOKENS } from "./theme-tokens";

const BLACK = toHexColor("#000000");
const WHITE = toHexColor("#ffffff");
const IMAGE_URLS: BackgroundImageUrls = { felt: "/felt.svg", walnut: "/walnut.svg" };
const HEX_VALUE = /^#[0-9a-f]{6}$/;

describe("ThemeV1 properties", () => {
  it("round-trips any valid theme through JSON unchanged", () => {
    fc.assert(
      fc.property(themeArb, (theme) => {
        expect(parseTheme(JSON.parse(JSON.stringify(theme)))).toEqual({
          ok: true,
          theme,
        });
      }),
    );
  });

  it("rejects a non-hex value in any colour token, naming exactly that token", () => {
    fc.assert(
      fc.property(
        themeArb,
        fc.constantFrom(...COLOR_TOKENS),
        fc.oneof(nonHexStringArb, nonStringArb),
        (theme, token, value) => {
          const input = replaceAt(
            JSON.parse(JSON.stringify(theme)),
            token.id.split("."),
            value,
          );
          const result = parseTheme(input);

          expect(result.ok ? [] : result.issues.map((issue) => issue.path)).toEqual([
            token.id,
          ]);
        },
      ),
    );
  });
});

describe("toCssVariables properties", () => {
  it("sets exactly the theme's colours, as hex colours, plus the background", () => {
    fc.assert(
      fc.property(themeArb, (theme) => {
        const variables = toCssVariables(theme, IMAGE_URLS);

        expect(Object.keys(variables).toSorted()).toEqual(
          [
            ...COLOR_TOKENS.map((token) => token.cssVariable),
            BACKGROUND_CSS_VARIABLE,
          ].toSorted(),
        );
        for (const token of COLOR_TOKENS) {
          expect(variables[token.cssVariable]).toBe(token.read(theme));
          expect(variables[token.cssVariable]).toMatch(HEX_VALUE);
        }
      }),
    );
  });
});

describe("contrast properties", () => {
  it("keeps luminance between 0 and 1", () => {
    fc.assert(
      fc.property(hexColorArb, (color) => {
        const luminance = relativeLuminance(color);

        expect(luminance).toBeGreaterThanOrEqual(0);
        expect(luminance).toBeLessThanOrEqual(1);
      }),
    );
  });

  it("gives ratios from 1 to 21 that do not depend on the order", () => {
    fc.assert(
      fc.property(hexColorArb, hexColorArb, (first, second) => {
        const ratio = contrastRatio(first, second);

        expect(ratio).toBeGreaterThanOrEqual(1);
        expect(ratio).toBeLessThanOrEqual(21);
        expect(contrastRatio(second, first)).toBe(ratio);
      }),
    );
  });

  it("finds every colour at least √21:1 away from black or from white", () => {
    fc.assert(
      fc.property(hexColorArb, (color) => {
        const best = Math.max(contrastRatio(color, BLACK), contrastRatio(color, WHITE));

        expect(best).toBeGreaterThanOrEqual(Math.sqrt(21) - 1e-9);
      }),
    );
  });

  it("measures every check of any theme within 1 to 21, against its level's minimum", () => {
    fc.assert(
      fc.property(themeArb, fc.constantFrom(...CONTRAST_LEVELS), (theme, level) => {
        for (const check of checkThemeContrast(theme, level)) {
          expect(check.ratio).toBeGreaterThanOrEqual(1);
          expect(check.ratio).toBeLessThanOrEqual(21);
          if (check.id !== "sides-apart") {
            expect(check.passes).toBe(check.ratio >= check.minimum);
          }
        }
      }),
    );
  });
});
