import { act, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { getThemePreset, type ThemeV1 } from "../domain/theme";
import { setPreferredColorScheme } from "../test/match-media";
import { App } from "./App";

// The theme root has no role or name, so it is found by its test id (TY740).
function expectThemeApplied(theme: ThemeV1): HTMLElement {
  const root = screen.getByTestId("theme-root");
  expect(root.style.getPropertyValue("--theme-ui-surface")).toBe(theme.ui.surface);
  expect(root.style.getPropertyValue("--theme-points-odd")).toBe(theme.points.odd);
  return root;
}

describe("App", () => {
  it("renders the product name as the page heading", () => {
    render(<App />);

    expect(
      screen.getByRole("heading", { level: 1, name: "Backgammon AI" }),
    ).toBeInTheDocument();
  });

  it("wears Classic Tournament when the system is light", () => {
    render(<App />);

    expectThemeApplied(getThemePreset("classic-tournament").theme);
  });

  it("wears Midnight when the system is dark", () => {
    setPreferredColorScheme("dark");

    render(<App />);

    expectThemeApplied(getThemePreset("midnight").theme);
  });

  it("re-themes in place, without a reload, when the system switches", () => {
    render(<App />);
    const root = expectThemeApplied(getThemePreset("classic-tournament").theme);
    const heading = screen.getByRole("heading", { level: 1, name: "Backgammon AI" });

    act(() => {
      setPreferredColorScheme("dark");
    });

    expect(expectThemeApplied(getThemePreset("midnight").theme)).toBe(root);
    expect(screen.getByRole("heading", { level: 1, name: "Backgammon AI" })).toBe(
      heading,
    );
  });
});
