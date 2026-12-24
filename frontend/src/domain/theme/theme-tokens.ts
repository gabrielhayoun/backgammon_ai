import type { HexColor } from "./hex-color";
import type { ThemeV1 } from "./theme-schema";

/** The groups of colour tokens, in the order the catalogue and the docs list them. */
export const COLOR_TOKEN_GROUPS = Object.freeze([
  "ui",
  "board",
  "points",
  "checkers",
  "dice",
  "cube",
] as const);

/** One group of colour tokens: UI chrome, board, points, checkers, dice or cube. */
export type ColorTokenGroup = (typeof COLOR_TOKEN_GROUPS)[number];

/** The dotted paths of the colour fields under `T`, such as `checkers.white.fill`. */
type ColorPaths<T, Prefix extends string = ""> = {
  [Key in keyof T & string]: T[Key] extends HexColor
    ? `${Prefix}${Key}`
    : T[Key] extends object
      ? ColorPaths<T[Key], `${Prefix}${Key}.`>
      : never;
}[keyof T & string];

/**
 * The id of a colour token: the path of its field in a {@link ThemeV1}, such as
 * `ui.textMuted` or `checkers.white.marker.color`. Derived from the schema, so a misspelt
 * id does not compile.
 */
export type ColorTokenId = ColorPaths<Omit<ThemeV1, "version" | "name" | "background">>;

/** A CSS custom property set by a theme, such as `--theme-points-odd`. */
export type ThemeCssVariable = `--theme-${string}`;

/** One colour of a theme, and the names it goes by in CSS and in Tailwind. */
export interface ColorToken {
  /** The path of the colour in a {@link ThemeV1}. */
  readonly id: ColorTokenId;
  readonly group: ColorTokenGroup;
  /** The CSS variable a theme provider sets, such as `--theme-ui-text-muted`. */
  readonly cssVariable: ThemeCssVariable;
  /** The Tailwind colour name, such as `ui-text-muted` for `text-ui-text-muted`. */
  readonly tailwindColor: string;
  /** What the colour paints. */
  readonly description: string;
  /** Reads the token's colour from a theme. */
  readonly read: (theme: ThemeV1) => HexColor;
}

/** The variable that holds a theme's page background, as a CSS `background` value. */
export const BACKGROUND_CSS_VARIABLE = "--theme-background";

const CSS_VARIABLE_PREFIX = "--theme-";

interface TokenDefinition {
  readonly group: ColorTokenGroup;
  readonly description: string;
  readonly read: (theme: ThemeV1) => HexColor;
}

// One entry per colour field of ThemeV1, in catalogue order. Keyed by the union of ids,
// the record makes the compiler reject a missing, extra or misspelt token.
const TOKEN_TABLE: Readonly<Record<ColorTokenId, TokenDefinition>> = {
  "ui.surface": {
    group: "ui",
    description: "Panels and cards that hold text and controls",
    read: (theme) => theme.ui.surface,
  },
  "ui.text": {
    group: "ui",
    description: "Text on UI surfaces",
    read: (theme) => theme.ui.text,
  },
  "ui.textMuted": {
    group: "ui",
    description: "Secondary text on UI surfaces",
    read: (theme) => theme.ui.textMuted,
  },
  "ui.accent": {
    group: "ui",
    description: "Buttons, links and selected controls",
    read: (theme) => theme.ui.accent,
  },
  "ui.onAccent": {
    group: "ui",
    description: "Text and icons on the accent colour",
    read: (theme) => theme.ui.onAccent,
  },
  "ui.border": {
    group: "ui",
    description: "Borders and dividers, which are decorative",
    read: (theme) => theme.ui.border,
  },
  "ui.focus": {
    group: "ui",
    description: "Focus indicators, on surfaces and on the board",
    read: (theme) => theme.ui.focus,
  },
  "board.frame": {
    group: "board",
    description: "The frame around the board",
    read: (theme) => theme.board.frame,
  },
  "board.bed": {
    group: "board",
    description: "The playing surface under the points",
    read: (theme) => theme.board.bed,
  },
  "board.bar": {
    group: "board",
    description: "The bar between the outer and home fields",
    read: (theme) => theme.board.bar,
  },
  "board.tray": {
    group: "board",
    description: "The bear-off trays and the cube rail",
    read: (theme) => theme.board.tray,
  },
  "board.highlight": {
    group: "board",
    description: "Highlighted points and places, such as legal destinations",
    read: (theme) => theme.board.highlight,
  },
  "points.odd": {
    group: "points",
    description: "Odd-numbered points, counted from the viewer",
    read: (theme) => theme.points.odd,
  },
  "points.even": {
    group: "points",
    description: "Even-numbered points, counted from the viewer",
    read: (theme) => theme.points.even,
  },
  "checkers.white.fill": {
    group: "checkers",
    description: "White's checkers",
    read: (theme) => theme.checkers.white.fill,
  },
  "checkers.white.edge": {
    group: "checkers",
    description: "The rim of White's checkers",
    read: (theme) => theme.checkers.white.edge,
  },
  "checkers.white.marker.color": {
    group: "checkers",
    description: "The marker on White's checkers, if it has one",
    read: (theme) => theme.checkers.white.marker.color,
  },
  "checkers.black.fill": {
    group: "checkers",
    description: "Black's checkers",
    read: (theme) => theme.checkers.black.fill,
  },
  "checkers.black.edge": {
    group: "checkers",
    description: "The rim of Black's checkers",
    read: (theme) => theme.checkers.black.edge,
  },
  "checkers.black.marker.color": {
    group: "checkers",
    description: "The marker on Black's checkers, if it has one",
    read: (theme) => theme.checkers.black.marker.color,
  },
  "dice.white.face": {
    group: "dice",
    description: "White's dice",
    read: (theme) => theme.dice.white.face,
  },
  "dice.white.pip": {
    group: "dice",
    description: "The pips on White's dice",
    read: (theme) => theme.dice.white.pip,
  },
  "dice.white.edge": {
    group: "dice",
    description: "The outline of White's dice",
    read: (theme) => theme.dice.white.edge,
  },
  "dice.black.face": {
    group: "dice",
    description: "Black's dice",
    read: (theme) => theme.dice.black.face,
  },
  "dice.black.pip": {
    group: "dice",
    description: "The pips on Black's dice",
    read: (theme) => theme.dice.black.pip,
  },
  "dice.black.edge": {
    group: "dice",
    description: "The outline of Black's dice",
    read: (theme) => theme.dice.black.edge,
  },
  "cube.face": {
    group: "cube",
    description: "The doubling cube",
    read: (theme) => theme.cube.face,
  },
  "cube.text": {
    group: "cube",
    description: "The value on the doubling cube",
    read: (theme) => theme.cube.text,
  },
  "cube.edge": {
    group: "cube",
    description: "The outline of the doubling cube",
    read: (theme) => theme.cube.edge,
  },
};

function toKebabCase(id: ColorTokenId): string {
  return id
    .replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`)
    .replaceAll(".", "-");
}

/**
 * Tells whether a value is a colour token id, such as `ui.textMuted`.
 *
 * @param value - Any value, for example a field path from a form.
 * @returns `true` when `value` names one of the {@link COLOR_TOKENS}.
 */
export function isColorTokenId(value: unknown): value is ColorTokenId {
  return typeof value === "string" && Object.hasOwn(TOKEN_TABLE, value);
}

/**
 * Names the CSS variable of a colour token.
 *
 * @param id - A token id, such as `ui.textMuted`.
 * @returns The variable, such as `--theme-ui-text-muted`.
 */
export function cssVariableOf(id: ColorTokenId): ThemeCssVariable {
  return `${CSS_VARIABLE_PREFIX}${toKebabCase(id)}`;
}

/**
 * Reads one colour of a theme.
 *
 * @param theme - A parsed theme.
 * @param id - The token to read, such as `points.odd`.
 * @returns The token's colour in that theme.
 */
export function readColor(theme: ThemeV1, id: ColorTokenId): HexColor {
  return TOKEN_TABLE[id].read(theme);
}

/**
 * Every colour token of a theme, grouped and in a fixed order (ADR-008). The SVG board,
 * Tailwind (`src/styles/theme.css`) and the docs all follow this list.
 */
export const COLOR_TOKENS: readonly ColorToken[] = Object.freeze(
  Object.keys(TOKEN_TABLE)
    .filter(isColorTokenId)
    .map((id) =>
      Object.freeze({
        id,
        ...TOKEN_TABLE[id],
        cssVariable: cssVariableOf(id),
        tailwindColor: toKebabCase(id),
      }),
    ),
);
