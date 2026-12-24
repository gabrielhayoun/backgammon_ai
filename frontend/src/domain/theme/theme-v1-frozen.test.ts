import { describe, expect, it } from "vitest";

import { THEME_PRESETS } from "./theme-presets";
import { parseTheme } from "./theme-schema";

// ThemeV1 is frozen (ADR-008, decision 7; BG-42 Q007): players store and share themes
// from M3 on, so a theme saved today must parse for ever. The texts below are stored V1
// themes, written out in full and never edited. If one stops parsing, do not edit it:
// the schema change that broke it needs a `ThemeV2` and a migration from V1.

const FROZEN_COLOURS = `
  "ui": {
    "surface": "#102030", "text": "#f0f0f0", "textMuted": "#c0c0d0",
    "accent": "#e0a030", "onAccent": "#101010", "border": "#405060", "focus": "#ffee88"
  },
  "board": {
    "frame": "#201008", "bed": "#2a6048", "bar": "#180c06", "tray": "#180c06",
    "highlight": "#f0d060"
  },
  "points": { "odd": "#e8dcc0", "even": "#202020" },
  "checkers": {
    "white": {
      "fill": "#fafafa", "edge": "#202020", "marker": { "shape": "ring", "color": "#202020" }
    },
    "black": {
      "fill": "#181818", "edge": "#e0e0e0", "marker": { "shape": "none", "color": "#e0e0e0" }
    }
  },
  "dice": {
    "white": { "face": "#fafafa", "pip": "#181818", "edge": "#202020" },
    "black": { "face": "#181818", "pip": "#fafafa", "edge": "#e0e0e0" }
  },
  "cube": { "face": "#fafafa", "text": "#181818", "edge": "#181818" }
`;

const FROZEN_BACKGROUNDS = {
  solid: `{ "kind": "solid", "color": "#0b1020" }`,
  gradient: `{ "kind": "gradient", "angle": 135, "stops": ["#0b1020", "#203060", "#402080"] }`,
  pattern: `{ "kind": "pattern", "pattern": "stripes", "color": "#0b1020", "ink": "#182040", "size": 24 }`,
  image: `{ "kind": "image", "image": "walnut", "color": "#3b2416" }`,
};

function frozenTheme(background: string): string {
  return `{ "version": 1, "name": "Frozen V1", ${FROZEN_COLOURS}, "background": ${background} }`;
}

describe("ThemeV1 stays frozen", () => {
  it.each(Object.entries(FROZEN_BACKGROUNDS))(
    "still accepts a stored V1 theme with a %s background, unchanged",
    (_kind, background) => {
      const stored: unknown = JSON.parse(frozenTheme(background));

      const result = parseTheme(stored);

      expect(result).toEqual({ ok: true, theme: stored });
    },
  );

  it.each(THEME_PRESETS)(
    "still accepts the $theme.name preset as stored JSON, unchanged",
    (preset) => {
      const stored: unknown = JSON.parse(JSON.stringify(preset.theme));

      expect(parseTheme(stored)).toEqual({ ok: true, theme: preset.theme });
    },
  );

  it.each([
    [
      "a version that is not 1",
      frozenTheme(FROZEN_BACKGROUNDS.solid).replace('"version": 1', '"version": 2'),
      "version",
    ],
    [
      "a colour that is not hex",
      frozenTheme(FROZEN_BACKGROUNDS.solid).replace("#102030", "rgb(1 2 3)"),
      "ui.surface",
    ],
    [
      "a field ThemeV1 does not have",
      frozenTheme(FROZEN_BACKGROUNDS.solid).replace(
        '"version": 1,',
        '"version": 1, "extra": 1,',
      ),
      "extra",
    ],
  ])("still refuses %s, naming the field", (_name, text, path) => {
    const result = parseTheme(JSON.parse(text));

    expect(!result.ok && result.issues.map((issue) => issue.path)).toContain(path);
  });
});
