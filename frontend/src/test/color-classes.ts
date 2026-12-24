import { COLOR_TOKENS } from "../domain/theme";

const TOKEN_COLOURS: ReadonlySet<string> = new Set(
  COLOR_TOKENS.map((token) => token.tailwindColor),
);

/** Tailwind utility families whose value can be a colour, and that value. */
const COLOUR_FAMILY =
  /^(?:fill|stroke|bg|text|border|outline|ring|shadow|decoration|accent|caret|divide|placeholder|from|via|to)-(.+)$/;

/** Values of those families that are not colours: sizes, styles, offsets, sides, alignment. */
const NOT_A_COLOUR =
  /^(?:\d+(?:\.\d+)?|px|none|solid|dashed|dotted|double|hidden|inset|offset-.+|[xytrblse](?:-\d+)?|xs|sm|base|lg|[2-9]?xl|left|center|right|justify|start|end)$/;

/** A colour written out inside an arbitrary value, such as `[#ffffff]` or `[rgb(0_0_0)]`. */
const LITERAL_COLOUR =
  /#|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\(|\b(?:white|black|transparent)\b/i;

function utilityOf(className: string): string {
  // Variants (`focus-visible:`) end at the last colon before any arbitrary value, and a
  // leading dash makes a utility negative.
  const bracket = className.indexOf("[");
  const head = bracket === -1 ? className : className.slice(0, bracket);
  return className.slice(head.lastIndexOf(":") + 1).replace(/^-/, "");
}

/**
 * Checks that a class name paints only with the theme's tokens (ADR-008): a Tailwind
 * colour utility must use a token's colour, such as `fill-points-odd`; utilities that do
 * not set a colour (`outline-3`, `text-center`, `absolute`) pass.
 *
 * @param className - One class name, variants included (`focus-visible:outline-ui-focus`).
 * @returns An issue for a colour that is not a token, or nothing.
 */
export function colorClassIssues(className: string): readonly string[] {
  const value = COLOUR_FAMILY.exec(utilityOf(className))?.[1];
  const fine =
    value === undefined ||
    TOKEN_COLOURS.has(value) ||
    NOT_A_COLOUR.test(value) ||
    (value.startsWith("[") && !LITERAL_COLOUR.test(value));
  return fine ? [] : [`${className} is not the colour of a theme token`];
}
