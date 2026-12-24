import fc from "fast-check";

import {
  BACKGROUND_IMAGES,
  BACKGROUND_PATTERNS,
  GRADIENT_ANGLE,
  GRADIENT_STOP_COUNT,
  type HexColor,
  MARKER_SHAPES,
  PATTERN_SIZE,
  THEME_NAME_MAX_LENGTH,
  THEME_V1_VERSION,
  type ThemeBackground,
  type ThemeV1,
  toHexColor,
} from "../../domain/theme";

const LARGEST_COLOUR = 0xffffff;
const HEX_DIGITS = 6;

/** Any colour a theme stores: `#` and six lower-case hex digits. */
export const hexColorArb: fc.Arbitrary<HexColor> = fc
  .integer({ min: 0, max: LARGEST_COLOUR })
  .map((value) => toHexColor(`#${value.toString(16).padStart(HEX_DIGITS, "0")}`));

/** Strings that are not `#` and six hex digits, from near misses to arbitrary text. */
export const nonHexStringArb: fc.Arbitrary<string> = fc.oneof(
  fc.constantFrom(
    "red",
    "transparent",
    "#fff",
    "#ffff",
    "#11223344",
    "#12345g",
    " #112233",
    "rgb(0 0 0)",
    "var(--theme-ui-text)",
    'url("x.png")',
  ),
  fc.string().filter((value) => !/^#[0-9a-fA-F]{6}$/.test(value)),
);

/** Values that are not even strings. */
export const nonStringArb: fc.Arbitrary<unknown> = fc.oneof(
  fc.integer(),
  fc.boolean(),
  fc.constant(null),
  fc.constant({}),
  fc.constant([]),
);

/** Any valid theme name: 1 to 40 characters, without surrounding spaces. */
export const themeNameArb: fc.Arbitrary<string> = fc
  .string({ minLength: 1, maxLength: THEME_NAME_MAX_LENGTH })
  .map((name) => name.trim())
  .filter((name) => name.length > 0);

/** Any valid page background, of every kind. */
export const themeBackgroundArb: fc.Arbitrary<ThemeBackground> = fc.oneof(
  fc.record({ kind: fc.constant("solid"), color: hexColorArb }),
  fc.record({
    kind: fc.constant("gradient"),
    angle: fc.integer(GRADIENT_ANGLE),
    stops: fc.array(hexColorArb, {
      minLength: GRADIENT_STOP_COUNT.min,
      maxLength: GRADIENT_STOP_COUNT.max,
    }),
  }),
  fc.record({
    kind: fc.constant("pattern"),
    pattern: fc.constantFrom(...BACKGROUND_PATTERNS),
    color: hexColorArb,
    ink: hexColorArb,
    size: fc.integer(PATTERN_SIZE),
  }),
  fc.record({
    kind: fc.constant("image"),
    image: fc.constantFrom(...BACKGROUND_IMAGES),
    color: hexColorArb,
  }),
);

const checkerArb = fc.record({
  fill: hexColorArb,
  edge: hexColorArb,
  marker: fc.record({ shape: fc.constantFrom(...MARKER_SHAPES), color: hexColorArb }),
});

const dieArb = fc.record({ face: hexColorArb, pip: hexColorArb, edge: hexColorArb });

/** Any valid theme: random colours, names, markers and backgrounds. */
export const themeArb: fc.Arbitrary<ThemeV1> = fc.record({
  version: fc.constant(THEME_V1_VERSION),
  name: themeNameArb,
  ui: fc.record({
    surface: hexColorArb,
    text: hexColorArb,
    textMuted: hexColorArb,
    accent: hexColorArb,
    onAccent: hexColorArb,
    border: hexColorArb,
    focus: hexColorArb,
  }),
  board: fc.record({
    frame: hexColorArb,
    bed: hexColorArb,
    bar: hexColorArb,
    tray: hexColorArb,
    highlight: hexColorArb,
  }),
  points: fc.record({ odd: hexColorArb, even: hexColorArb }),
  checkers: fc.record({ white: checkerArb, black: checkerArb }),
  dice: fc.record({ white: dieArb, black: dieArb }),
  cube: fc.record({ face: hexColorArb, text: hexColorArb, edge: hexColorArb }),
  background: themeBackgroundArb,
});
