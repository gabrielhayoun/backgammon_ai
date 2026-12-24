import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import {
  backgroundToCss,
  COLOR_TOKENS,
  colorSchemeOf,
  THEME_PRESETS,
} from "../../domain/theme";
import { BACKGROUND_IMAGE_URLS } from "./background-images";
import { ThemeProvider } from "./ThemeProvider";

describe("every preset through ThemeProvider", () => {
  it.each(THEME_PRESETS.map((preset) => [preset.theme.name, preset.theme] as const))(
    "applies %s: every token, the background and the colour scheme",
    (name, theme) => {
      render(
        <ThemeProvider theme={theme}>
          <h1>{name}</h1>
        </ThemeProvider>,
      );
      const root = screen.getByTestId("theme-root");

      expect(screen.getByRole("heading", { name })).toBeInTheDocument();
      for (const token of COLOR_TOKENS) {
        expect(root.style.getPropertyValue(token.cssVariable)).toBe(token.read(theme));
      }
      expect(root.style.getPropertyValue("--theme-background")).toBe(
        backgroundToCss(theme.background, BACKGROUND_IMAGE_URLS),
      );
      expect(root.style.colorScheme).toBe(colorSchemeOf(theme));
    },
  );
});
