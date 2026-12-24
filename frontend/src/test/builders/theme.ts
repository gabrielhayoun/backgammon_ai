import type { ThemeV1Input } from "../../domain/theme";

/**
 * A valid theme as JSON, with a solid background and no checker markers. Each call
 * returns new objects, so a test can build variants from it.
 *
 * @returns A theme that `parseTheme` accepts.
 */
export function buildThemeInput(): ThemeV1Input {
  return {
    version: 1,
    name: "Test theme",
    ui: {
      surface: "#ffffff",
      text: "#111111",
      textMuted: "#555555",
      accent: "#1d4ed8",
      onAccent: "#ffffff",
      border: "#cccccc",
      focus: "#b91c1c",
    },
    board: {
      frame: "#3f2a1d",
      bed: "#e9dfc9",
      bar: "#3f2a1d",
      tray: "#3f2a1d",
      highlight: "#1d4ed8",
    },
    points: { odd: "#7a1f1f", even: "#20334d" },
    checkers: {
      white: {
        fill: "#fafafa",
        edge: "#222222",
        marker: { shape: "none", color: "#222222" },
      },
      black: {
        fill: "#1b1b1b",
        edge: "#e5e5e5",
        marker: { shape: "none", color: "#e5e5e5" },
      },
    },
    dice: {
      white: { face: "#fafafa", pip: "#111111", edge: "#222222" },
      black: { face: "#1b1b1b", pip: "#fafafa", edge: "#e5e5e5" },
    },
    cube: { face: "#fafafa", text: "#111111", edge: "#222222" },
    background: { kind: "solid", color: "#d9d4c7" },
  };
}
