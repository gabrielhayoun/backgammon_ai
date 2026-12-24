import { contrastRatio } from "./contrast";
import type { ThemeV1 } from "./theme-schema";
import { type ColorTokenId, readColor } from "./theme-tokens";

/** The contrast levels a theme can be checked against. */
export const CONTRAST_LEVELS = Object.freeze(["standard", "enhanced"] as const);

/**
 * `standard` follows WCAG 2.x AA (1.4.3 for text, 1.4.11 for graphics); `enhanced` asks
 * 7:1 of everything, the AAA text level, as the High Contrast preset does.
 */
export type ContrastLevel = (typeof CONTRAST_LEVELS)[number];

/** Whether a check concerns text (or text-like marks such as pips) or graphics. */
export type ContrastCategory = "text" | "graphic";

/** The lowest contrast ratio each level accepts, per category. */
export const CONTRAST_MINIMUMS: Readonly<
  Record<ContrastLevel, Readonly<Record<ContrastCategory, number>>>
> = Object.freeze({
  standard: Object.freeze({ text: 4.5, graphic: 3 }),
  enhanced: Object.freeze({ text: 7, graphic: 7 }),
});

/** One measured contrast requirement of a theme. */
export interface ContrastCheck {
  /** A stable, kebab-case name, such as `white-checkers-on-odd-points`. */
  readonly id: string;
  readonly category: ContrastCategory;
  /** What must stand out from what, in words. */
  readonly description: string;
  /** The tokens drawn on top; the best of them counts (a fill or its rim). */
  readonly foreground: readonly ColorTokenId[];
  /** The token they are drawn on. */
  readonly background: ColorTokenId;
  /** The measured contrast ratio, unrounded. */
  readonly ratio: number;
  /** The lowest ratio the level accepts for this category. */
  readonly minimum: number;
  readonly passes: boolean;
}

type Requirement = Pick<
  ContrastCheck,
  "id" | "category" | "description" | "foreground" | "background"
>;

const SIDES = Object.freeze(["white", "black"] as const);

type ThemeSide = (typeof SIDES)[number];

const SIDE_NAMES: Readonly<Record<ThemeSide, string>> = Object.freeze({
  white: "White's",
  black: "Black's",
});

/** The surfaces checkers stand on: the points, the bed around their tips, the bar, the trays. */
const CHECKER_SURFACES = Object.freeze([
  { id: "on-odd-points", words: "on odd points", token: "points.odd" },
  { id: "on-even-points", words: "on even points", token: "points.even" },
  { id: "on-bed", words: "on the bed", token: "board.bed" },
  { id: "on-bar", words: "on the bar", token: "board.bar" },
  { id: "in-trays", words: "in the trays", token: "board.tray" },
] as const satisfies readonly {
  readonly id: string;
  readonly words: string;
  readonly token: ColorTokenId;
}[]);

function requirement(
  category: ContrastCategory,
  id: string,
  description: string,
  foreground: readonly ColorTokenId[],
  background: ColorTokenId,
): Requirement {
  return Object.freeze({
    id,
    category,
    description,
    foreground: Object.freeze([...foreground]),
    background,
  });
}

const REQUIREMENTS: readonly Requirement[] = Object.freeze([
  requirement("text", "ui-text", "UI text on surfaces", ["ui.text"], "ui.surface"),
  requirement(
    "text",
    "ui-text-muted",
    "Muted UI text on surfaces",
    ["ui.textMuted"],
    "ui.surface",
  ),
  requirement(
    "text",
    "ui-on-accent",
    "Text on the accent colour",
    ["ui.onAccent"],
    "ui.accent",
  ),
  requirement(
    "text",
    "cube-value",
    "The value on the cube",
    ["cube.text"],
    "cube.face",
  ),
  ...SIDES.map((side) =>
    requirement(
      "text",
      `${side}-dice-pips`,
      `Pips on ${SIDE_NAMES[side]} dice`,
      [`dice.${side}.pip`],
      `dice.${side}.face`,
    ),
  ),
  requirement(
    "graphic",
    "ui-accent",
    "Accent controls on surfaces",
    ["ui.accent"],
    "ui.surface",
  ),
  requirement(
    "graphic",
    "ui-focus-on-surfaces",
    "Focus indicators on surfaces",
    ["ui.focus"],
    "ui.surface",
  ),
  requirement(
    "graphic",
    "ui-focus-on-board",
    "Focus indicators on the board",
    ["ui.focus"],
    "board.bed",
  ),
  requirement(
    "graphic",
    "odd-points",
    "Odd points on the bed",
    ["points.odd"],
    "board.bed",
  ),
  requirement(
    "graphic",
    "even-points",
    "Even points on the bed",
    ["points.even"],
    "board.bed",
  ),
  requirement(
    "graphic",
    "highlight",
    "Highlights on the bed",
    ["board.highlight"],
    "board.bed",
  ),
  ...SIDES.flatMap((side) =>
    CHECKER_SURFACES.map((surface) =>
      requirement(
        "graphic",
        `${side}-checkers-${surface.id}`,
        `${SIDE_NAMES[side]} checkers ${surface.words}, by fill or rim`,
        [`checkers.${side}.fill`, `checkers.${side}.edge`],
        surface.token,
      ),
    ),
  ),
  ...SIDES.map((side) =>
    requirement(
      "graphic",
      `${side}-dice`,
      `${SIDE_NAMES[side]} dice on the bed, by face or outline`,
      [`dice.${side}.face`, `dice.${side}.edge`],
      "board.bed",
    ),
  ),
  requirement(
    "graphic",
    "cube",
    "The cube on its rail, by face or outline",
    ["cube.face", "cube.edge"],
    "board.tray",
  ),
]);

const SIDES_APART = requirement(
  "graphic",
  "sides-apart",
  "White's checkers against Black's, by colour or by marker shape",
  ["checkers.white.fill"],
  "checkers.black.fill",
);

function markerRequirement(side: ThemeSide): Requirement {
  return requirement(
    "graphic",
    `${side}-checker-markers`,
    `Markers on ${SIDE_NAMES[side]} checkers`,
    [`checkers.${side}.marker.color`],
    `checkers.${side}.fill`,
  );
}

/**
 * Measures a theme against the contrast requirements (ADR-008): text, UI controls and
 * focus, points, highlights, checkers on every surface they stand on, dice, the cube,
 * checker markers, and whether the two sides can be told apart. The sides pass on
 * contrast, or on marker shapes that differ.
 *
 * @param theme - A parsed theme.
 * @param level - `standard` for every preset, `enhanced` for High Contrast.
 * @returns One frozen check per requirement, in a fixed order.
 */
export function checkThemeContrast(
  theme: ThemeV1,
  level: ContrastLevel,
): readonly ContrastCheck[] {
  const minimums = CONTRAST_MINIMUMS[level];
  const measure = ({ foreground, background, ...rest }: Requirement): ContrastCheck => {
    const behind = readColor(theme, background);
    const ratio = Math.max(
      ...foreground.map((id) => contrastRatio(readColor(theme, id), behind)),
    );
    const minimum = minimums[rest.category];
    return Object.freeze({
      ...rest,
      foreground,
      background,
      ratio,
      minimum,
      passes: ratio >= minimum,
    });
  };
  const markerChecks = SIDES.filter(
    (side) => theme.checkers[side].marker.shape !== "none",
  ).map((side) => measure(markerRequirement(side)));
  const sidesByColour = measure(SIDES_APART);
  const sidesByShape =
    theme.checkers.white.marker.shape !== theme.checkers.black.marker.shape;
  return Object.freeze([
    ...REQUIREMENTS.map(measure),
    ...markerChecks,
    Object.freeze({ ...sidesByColour, passes: sidesByColour.passes || sidesByShape }),
  ]);
}
