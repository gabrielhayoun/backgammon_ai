import { z } from "zod";

import { describeValue } from "./describe-value";

declare const hexColorBrand: unique symbol;

/**
 * A colour as a theme stores it: `#` and six lower-case hex digits, such as `#1a2b3c`.
 * Themes accept no other colour form (FR-403), so every colour that reaches CSS has been
 * through {@link isHexColor}, {@link toHexColor} or {@link HEX_COLOR_SCHEMA}.
 */
export type HexColor = string & { readonly [hexColorBrand]: true };

const HEX_COLOR_PATTERN = /^#[0-9a-f]{6}$/;
const EXPECTED = "expected a hex colour such as #1a2b3c";

/**
 * Tells whether a value is a {@link HexColor}: `#` and six lower-case hex digits.
 *
 * @param value - Any value, typically read from untrusted data.
 * @returns `true` for a canonical hex colour; upper-case digits need {@link toHexColor}.
 */
export function isHexColor(value: unknown): value is HexColor {
  return typeof value === "string" && HEX_COLOR_PATTERN.test(value);
}

/**
 * Brands a hex colour written in any case, storing it in lower case.
 *
 * @param value - `#` and six hex digits, such as `#1A2B3C`.
 * @returns The colour in lower case, such as `#1a2b3c`.
 * @throws RangeError when `value` is not `#` and six hex digits.
 */
export function toHexColor(value: string): HexColor {
  const color = value.toLowerCase();
  if (!isHexColor(color)) {
    throw new RangeError(
      `A hex colour looks like #1a2b3c, got ${JSON.stringify(value)}.`,
    );
  }
  return color;
}

/**
 * The Zod schema for one theme colour: `#` and six hex digits in any case, parsed into a
 * lower-case {@link HexColor}. Its messages say what was expected and what was found.
 */
export const HEX_COLOR_SCHEMA = z
  .string({
    error: (issue) =>
      issue.input === undefined
        ? "is missing"
        : `${EXPECTED}, got ${describeValue(issue.input)}`,
  })
  .transform((value, context): HexColor => {
    const color = value.toLowerCase();
    if (isHexColor(color)) {
      return color;
    }
    context.issues.push({
      code: "custom",
      input: value,
      message: `${EXPECTED}, got ${JSON.stringify(value)}`,
    });
    return z.NEVER;
  });
