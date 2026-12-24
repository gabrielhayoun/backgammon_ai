import {
  type BackgroundImage,
  type BackgroundKind,
  type BackgroundPattern,
  type ColorTokenGroup,
  type ColorTokenId,
  type ColorVision,
  isColorTokenId,
  type MarkerShape,
} from "../../domain/theme";

/** What the editor calls each colour token: a label that is unique on the page. */
export const TOKEN_LABELS: Readonly<Record<ColorTokenId, string>> = Object.freeze({
  "ui.surface": "Panel surface",
  "ui.text": "Text",
  "ui.textMuted": "Muted text",
  "ui.accent": "Accent",
  "ui.onAccent": "Text on accent",
  "ui.border": "Border",
  "ui.focus": "Focus ring",
  "board.frame": "Board frame",
  "board.bed": "Board bed",
  "board.bar": "Bar",
  "board.tray": "Trays and cube rail",
  "board.highlight": "Highlight",
  "points.odd": "Odd points",
  "points.even": "Even points",
  "checkers.white.fill": "White checker fill",
  "checkers.white.edge": "White checker rim",
  "checkers.white.marker.color": "White checker marker",
  "checkers.black.fill": "Black checker fill",
  "checkers.black.edge": "Black checker rim",
  "checkers.black.marker.color": "Black checker marker",
  "dice.white.face": "White die face",
  "dice.white.pip": "White die pips",
  "dice.white.edge": "White die outline",
  "dice.black.face": "Black die face",
  "dice.black.pip": "Black die pips",
  "dice.black.edge": "Black die outline",
  "cube.face": "Cube face",
  "cube.text": "Cube value",
  "cube.edge": "Cube outline",
});

/** The titles of the token groups, as the editor's fieldsets are named. */
export const GROUP_TITLES: Readonly<Record<ColorTokenGroup, string>> = Object.freeze({
  ui: "Interface",
  board: "Board",
  points: "Points",
  checkers: "Checkers",
  dice: "Dice",
  cube: "Doubling cube",
});

/** The names of the page backgrounds' kinds. */
export const BACKGROUND_KIND_NAMES: Readonly<Record<BackgroundKind, string>> =
  Object.freeze({
    solid: "Solid colour",
    gradient: "Gradient",
    pattern: "Pattern",
    image: "Texture",
  });

/** The names of the patterns a pattern background can draw. */
export const PATTERN_NAMES: Readonly<Record<BackgroundPattern, string>> = Object.freeze(
  {
    dots: "Dots",
    grid: "Grid",
    stripes: "Stripes",
  },
);

/** The names of the built-in textures. */
export const TEXTURE_NAMES: Readonly<Record<BackgroundImage, string>> = Object.freeze({
  felt: "Felt",
  walnut: "Walnut",
});

/** The names of the checker marker shapes. */
export const MARKER_NAMES: Readonly<Record<MarkerShape, string>> = Object.freeze({
  none: "None",
  dot: "Dot",
  ring: "Ring",
  cross: "Cross",
  diamond: "Diamond",
});

/** The names of the ways of seeing, for the preview's switch. */
export const VISION_NAMES: Readonly<Record<ColorVision, string>> = Object.freeze({
  protanopia: "Protanopia (no red)",
  deuteranopia: "Deuteranopia (no green)",
  tritanopia: "Tritanopia (no blue)",
  greyscale: "Greyscale",
});

const FIELD_LABELS: ReadonlyMap<string, string> = new Map([
  ["name", "Theme name"],
  ["background.color", "Background colour"],
  ["background.ink", "Pattern ink"],
  ["background.angle", "Gradient angle"],
  ["background.size", "Pattern size"],
  ["background.pattern", "Pattern"],
  ["background.image", "Texture"],
  ["checkers.white.marker.shape", "White checker marker shape"],
  ["checkers.black.marker.shape", "Black checker marker shape"],
]);

const STOP_PATH = /^background\.stops\[(\d+)\]$/;

/**
 * Names a field by its path, as the editor labels it.
 *
 * @param path - A path as theme issues write it, such as `checkers.white.fill`.
 * @returns The label of a token or another field, such as `White checker fill`; the path
 *   itself for a field the editor does not know.
 */
export function labelOfPath(path: string): string {
  if (isColorTokenId(path)) {
    return TOKEN_LABELS[path];
  }
  const stop = STOP_PATH.exec(path)?.[1];
  if (stop !== undefined) {
    return `Gradient colour ${String(Number(stop) + 1)}`;
  }
  return FIELD_LABELS.get(path) ?? path;
}
