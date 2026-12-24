import type { ContrastLevel } from "./theme-contrast";
import type { ColorScheme } from "./theme-css";
import { parseThemeOrThrow, type ThemeV1, type ThemeV1Input } from "./theme-schema";

/** The ids of the built-in presets, in display order; safe in a URL. */
export const THEME_PRESET_IDS = Object.freeze([
  "classic-tournament",
  "walnut-and-brass",
  "midnight",
  "nordic-minimal",
  "colour-blind-safe",
  "high-contrast",
] as const);

/** The id of a built-in preset, such as `midnight`. */
export type ThemePresetId = (typeof THEME_PRESET_IDS)[number];

/** A built-in theme. */
export interface ThemePreset {
  readonly id: ThemePresetId;
  /** The theme; its `name` is the preset's display name. */
  readonly theme: ThemeV1;
  /** The contrast level every check of the theme passes (ADR-008). */
  readonly contrastLevel: ContrastLevel;
}

interface PresetDefinition {
  readonly contrastLevel: ContrastLevel;
  readonly theme: ThemeV1Input;
}

// The presets as JSON, the same format a user theme has. Each one is parsed when this
// module loads, and the tests check its contrast, so a slip fails at once.
const PRESET_DEFINITIONS: Readonly<Record<ThemePresetId, PresetDefinition>> = {
  "classic-tournament": {
    contrastLevel: "standard",
    theme: {
      version: 1,
      name: "Classic Tournament",
      ui: {
        surface: "#f7f3e8",
        text: "#1f1a14",
        textMuted: "#5b5146",
        accent: "#1f5c3a",
        onAccent: "#ffffff",
        border: "#d6cdb8",
        focus: "#1f140d",
      },
      board: {
        frame: "#3b2416",
        bed: "#3a7d52",
        bar: "#2e1c11",
        tray: "#2e1c11",
        highlight: "#f7d774",
      },
      points: { odd: "#efe5cc", even: "#151515" },
      checkers: {
        white: {
          fill: "#f6f0e1",
          edge: "#2b2b2b",
          marker: { shape: "none", color: "#2b2b2b" },
        },
        black: {
          fill: "#1c1c1c",
          edge: "#e6dcc4",
          marker: { shape: "none", color: "#e6dcc4" },
        },
      },
      dice: {
        white: { face: "#f6f0e1", pip: "#1c1c1c", edge: "#2b2b2b" },
        black: { face: "#1c1c1c", pip: "#f6f0e1", edge: "#e6dcc4" },
      },
      cube: { face: "#f6f0e1", text: "#1c1c1c", edge: "#1c1c1c" },
      background: { kind: "image", image: "felt", color: "#1f4d33" },
    },
  },
  "walnut-and-brass": {
    contrastLevel: "standard",
    theme: {
      version: 1,
      name: "Walnut & Brass",
      ui: {
        surface: "#f5ecdc",
        text: "#2a1d12",
        textMuted: "#5e4a36",
        accent: "#7a4a1e",
        onAccent: "#ffffff",
        border: "#d9c6a5",
        focus: "#a87a26",
      },
      board: {
        frame: "#24150b",
        bed: "#3b2414",
        bar: "#24150b",
        tray: "#24150b",
        highlight: "#7fd1c7",
      },
      points: { odd: "#c9a253", even: "#efe3c8" },
      checkers: {
        white: {
          fill: "#f6eedb",
          edge: "#3b2414",
          marker: { shape: "none", color: "#3b2414" },
        },
        black: {
          fill: "#2b1a10",
          edge: "#c9a253",
          marker: { shape: "none", color: "#c9a253" },
        },
      },
      dice: {
        white: { face: "#f6eedb", pip: "#2b1a10", edge: "#3b2414" },
        black: { face: "#2b1a10", pip: "#e3c77f", edge: "#c9a253" },
      },
      cube: { face: "#c9a253", text: "#2b1a10", edge: "#2b1a10" },
      background: { kind: "image", image: "walnut", color: "#5a3a22" },
    },
  },
  midnight: {
    contrastLevel: "standard",
    theme: {
      version: 1,
      name: "Midnight",
      ui: {
        surface: "#161b2e",
        text: "#e8ecf6",
        textMuted: "#a9b3cc",
        accent: "#7aa2ff",
        onAccent: "#0b1020",
        border: "#2c3552",
        focus: "#ffd166",
      },
      board: {
        frame: "#0b0f1c",
        bed: "#1a2240",
        bar: "#0b0f1c",
        tray: "#0b0f1c",
        highlight: "#4fd1c5",
      },
      points: { odd: "#6f86c6", even: "#7c5cbf" },
      checkers: {
        white: {
          fill: "#e9edf7",
          edge: "#0b0f1c",
          marker: { shape: "none", color: "#0b0f1c" },
        },
        black: {
          fill: "#b45309",
          edge: "#0b0f1c",
          marker: { shape: "none", color: "#0b0f1c" },
        },
      },
      dice: {
        white: { face: "#e9edf7", pip: "#0b1020", edge: "#0b0f1c" },
        black: { face: "#b45309", pip: "#ffffff", edge: "#0b0f1c" },
      },
      cube: { face: "#e9edf7", text: "#0b1020", edge: "#0b0f1c" },
      background: {
        kind: "gradient",
        angle: 160,
        stops: ["#0b1020", "#1b2a4a", "#0b1020"],
      },
    },
  },
  "nordic-minimal": {
    contrastLevel: "standard",
    theme: {
      version: 1,
      name: "Nordic Minimal",
      ui: {
        surface: "#ffffff",
        text: "#1d2329",
        textMuted: "#56606b",
        accent: "#2f5f8a",
        onAccent: "#ffffff",
        border: "#d5dbe1",
        focus: "#2f5f8a",
      },
      board: {
        frame: "#c9cfd6",
        bed: "#f2f4f6",
        bar: "#c9cfd6",
        tray: "#c9cfd6",
        highlight: "#c2410c",
      },
      points: { odd: "#7d8b99", even: "#4f7a6a" },
      checkers: {
        white: {
          fill: "#ffffff",
          edge: "#3a434d",
          marker: { shape: "none", color: "#3a434d" },
        },
        black: {
          fill: "#2b3138",
          edge: "#ffffff",
          marker: { shape: "none", color: "#ffffff" },
        },
      },
      dice: {
        white: { face: "#ffffff", pip: "#1d2329", edge: "#3a434d" },
        black: { face: "#2b3138", pip: "#ffffff", edge: "#2b3138" },
      },
      cube: { face: "#ffffff", text: "#1d2329", edge: "#3a434d" },
      background: {
        kind: "pattern",
        pattern: "dots",
        color: "#eef1f4",
        ink: "#d3d9e0",
        size: 18,
      },
    },
  },
  // Okabe–Ito colours: orange and blue checkers differ in hue for every common
  // colour-vision deficiency, and the dot and cross tell the sides apart without colour.
  "colour-blind-safe": {
    contrastLevel: "standard",
    theme: {
      version: 1,
      name: "Colour-blind Safe",
      ui: {
        surface: "#ffffff",
        text: "#000000",
        textMuted: "#4d4d4d",
        accent: "#0072b2",
        onAccent: "#ffffff",
        border: "#cccccc",
        focus: "#d55e00",
      },
      board: {
        frame: "#3d3d3d",
        bed: "#f5f5f5",
        bar: "#3d3d3d",
        tray: "#3d3d3d",
        highlight: "#009e73",
      },
      points: { odd: "#595959", even: "#8a8a8a" },
      checkers: {
        white: {
          fill: "#e69f00",
          edge: "#000000",
          marker: { shape: "dot", color: "#000000" },
        },
        black: {
          fill: "#0072b2",
          edge: "#ffffff",
          marker: { shape: "cross", color: "#ffffff" },
        },
      },
      dice: {
        white: { face: "#e69f00", pip: "#000000", edge: "#000000" },
        black: { face: "#0072b2", pip: "#ffffff", edge: "#000000" },
      },
      cube: { face: "#f0e442", text: "#000000", edge: "#000000" },
      background: { kind: "solid", color: "#e9ecef" },
    },
  },
  // Every check at 7:1 or more: black and white, with yellow, cyan and green accents.
  "high-contrast": {
    contrastLevel: "enhanced",
    theme: {
      version: 1,
      name: "High Contrast",
      ui: {
        surface: "#000000",
        text: "#ffffff",
        textMuted: "#e6e6e6",
        accent: "#ffff00",
        onAccent: "#000000",
        border: "#ffffff",
        focus: "#00ffff",
      },
      board: {
        frame: "#ffffff",
        bed: "#000000",
        bar: "#ffffff",
        tray: "#ffffff",
        highlight: "#00ff00",
      },
      points: { odd: "#ffffff", even: "#ffff00" },
      checkers: {
        white: {
          fill: "#ffffff",
          edge: "#000000",
          marker: { shape: "none", color: "#000000" },
        },
        black: {
          fill: "#000000",
          edge: "#ffffff",
          marker: { shape: "none", color: "#ffffff" },
        },
      },
      dice: {
        white: { face: "#ffffff", pip: "#000000", edge: "#000000" },
        black: { face: "#000000", pip: "#ffffff", edge: "#ffffff" },
      },
      cube: { face: "#ffffff", text: "#000000", edge: "#000000" },
      background: { kind: "solid", color: "#000000" },
    },
  },
};

function buildPreset(id: ThemePresetId): ThemePreset {
  const { theme, contrastLevel } = PRESET_DEFINITIONS[id];
  return Object.freeze({
    id,
    theme: parseThemeOrThrow(theme, `preset ${id}`),
    contrastLevel,
  });
}

const PRESETS_BY_ID: Readonly<Record<ThemePresetId, ThemePreset>> = Object.freeze({
  "classic-tournament": buildPreset("classic-tournament"),
  "walnut-and-brass": buildPreset("walnut-and-brass"),
  midnight: buildPreset("midnight"),
  "nordic-minimal": buildPreset("nordic-minimal"),
  "colour-blind-safe": buildPreset("colour-blind-safe"),
  "high-contrast": buildPreset("high-contrast"),
});

/**
 * The six built-in presets, in display order (FR-402): Classic Tournament, Walnut & Brass,
 * Midnight, Nordic Minimal, Colour-blind Safe and High Contrast.
 */
export const THEME_PRESETS: readonly ThemePreset[] = Object.freeze(
  THEME_PRESET_IDS.map((id) => PRESETS_BY_ID[id]),
);

/**
 * Tells whether a value is the id of a built-in preset, for example a URL parameter.
 *
 * @param value - Any value.
 * @returns `true` when `value` is one of {@link THEME_PRESET_IDS}.
 */
export function isThemePresetId(value: unknown): value is ThemePresetId {
  return typeof value === "string" && Object.hasOwn(PRESETS_BY_ID, value);
}

/**
 * Finds a built-in preset.
 *
 * @param id - The preset's id.
 * @returns The preset.
 */
export function getThemePreset(id: ThemePresetId): ThemePreset {
  return PRESETS_BY_ID[id];
}

/**
 * Picks the preset to show before the player has chosen one (preferences arrive in M3).
 *
 * @param scheme - The system colour scheme.
 * @returns Classic Tournament when light, Midnight when dark.
 */
export function defaultThemePreset(scheme: ColorScheme): ThemePreset {
  return getThemePreset(scheme === "dark" ? "midnight" : "classic-tournament");
}
