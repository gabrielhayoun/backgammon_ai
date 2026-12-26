import { act, render, screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { getThemePreset, parseThemeOrThrow, THEME_PRESETS } from "../../domain/theme";
import { Preferences, PREFERENCES_STORAGE_KEY } from "../../shared/preferences";
import { ThemeProvider } from "../../shared/theme";
import { buildThemeInput } from "../../test/builders/theme";
import { setPrefersReducedMotion } from "../../test/match-media";
import { MemoryStorage } from "../../test/memory-storage";
import { SettingsPage } from "./SettingsPage";

function renderPage(preferences = new Preferences(new MemoryStorage())) {
  render(
    <ThemeProvider theme={getThemePreset("classic-tournament").theme}>
      <SettingsPage preferences={preferences}>
        <a href="/settings/theme">Design your own theme</a>
      </SettingsPage>
    </ThemeProvider>,
  );
  return preferences;
}

function themeGroup() {
  return screen.getByRole("group", { name: "Choose a theme" });
}

describe("SettingsPage", () => {
  it("has a heading, a theme section, the game feel controls and the editor's link", () => {
    renderPage();

    expect(screen.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
    expect(screen.getByRole("heading", { level: 2, name: "Theme" })).toBeVisible();
    expect(screen.getByRole("heading", { level: 2, name: "Game feel" })).toBeVisible();
    expect(screen.getByRole("link", { name: "Design your own theme" })).toBeVisible();
    expect(screen.getByRole("group", { name: "Animation speed" })).toBeVisible();
    expect(screen.getByRole("checkbox", { name: "Sound effects" })).toBeChecked();
    expect(
      screen.getByRole("checkbox", {
        name: "Announce new commentary to screen readers",
      }),
    ).toBeChecked();
  });

  it("turns the announcement of commentary off and on in the preferences", async () => {
    const preferences = renderPage();
    const box = screen.getByRole("checkbox", {
      name: "Announce new commentary to screen readers",
    });

    await userEvent.click(box);
    expect(preferences.store.getState().announceCommentary).toBe(false);

    await userEvent.click(box);
    expect(preferences.store.getState().announceCommentary).toBe(true);
  });

  it("changes the animation speed and the sound in the preferences", async () => {
    const preferences = renderPage();

    await userEvent.click(screen.getByRole("radio", { name: "Slow" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "Sound effects" }));

    expect(preferences.store.getState()).toMatchObject({ speed: "slow", sound: false });
  });

  it("says so when the system asks for reduced motion", () => {
    setPrefersReducedMotion(true);
    renderPage();

    expect(screen.getByText(/asks for reduced motion/)).toBeVisible();
  });
});

describe("PresetPicker on the settings page", () => {
  it("offers the system's default and the six presets, in order", () => {
    renderPage();

    const names = within(themeGroup())
      .getAllByRole("radio")
      .map((radio) => radio.getAttribute("aria-labelledby"))
      .map((id) =>
        id === null ? "" : (document.getElementById(id)?.textContent ?? ""),
      );

    expect(names).toEqual([
      "Match my system",
      ...THEME_PRESETS.map((preset) => preset.theme.name),
    ]);
  });

  it("checks 'Match my system' when nothing is stored, and describes each option", () => {
    renderPage();

    const system = screen.getByRole("radio", { name: "Match my system" });
    expect(system).toBeChecked();
    expect(system).toHaveAccessibleDescription(
      "Classic Tournament when your system is light, Midnight when it is dark.",
    );
    expect(screen.getByRole("radio", { name: "Midnight" })).not.toBeChecked();
    expect(
      screen.getByRole("radio", { name: "Colour-blind Safe" }),
    ).toHaveAccessibleDescription(/Orange and blue/);
  });

  it("chooses a preset at once, and keeps it in the storage", async () => {
    const storage = new MemoryStorage();
    const preferences = renderPage(new Preferences(storage));

    await userEvent.click(screen.getByRole("radio", { name: "Walnut & Brass" }));

    expect(screen.getByRole("radio", { name: "Walnut & Brass" })).toBeChecked();
    expect(preferences.store.getState().theme).toEqual({
      kind: "preset",
      id: "walnut-and-brass",
    });
    expect(JSON.parse(storage.items.get(PREFERENCES_STORAGE_KEY) ?? "")).toMatchObject({
      version: 1,
      theme: { kind: "preset", id: "walnut-and-brass" },
    });
  });

  it("goes back to the system's default", async () => {
    const preferences = new Preferences(new MemoryStorage());
    preferences.setTheme({ kind: "preset", id: "midnight" });
    renderPage(preferences);

    await userEvent.click(screen.getByRole("radio", { name: "Match my system" }));

    expect(preferences.store.getState().theme).toEqual({ kind: "system" });
  });

  it("is a native radio group that the arrow keys move through", async () => {
    const preferences = renderPage();
    await userEvent.click(screen.getByRole("radio", { name: "Match my system" }));

    await userEvent.keyboard("{ArrowDown}");

    expect(screen.getByRole("radio", { name: "Classic Tournament" })).toBeChecked();
    expect(preferences.store.getState().theme).toEqual({
      kind: "preset",
      id: "classic-tournament",
    });
  });

  it("follows the store when the choice changes elsewhere", () => {
    const preferences = renderPage();

    act(() => {
      preferences.setTheme({ kind: "preset", id: "high-contrast" });
    });

    expect(screen.getByRole("radio", { name: "High Contrast" })).toBeChecked();
  });

  it("lists the player's saved theme, and chooses it", async () => {
    const preferences = new Preferences(new MemoryStorage());
    preferences.saveCustomTheme(
      parseThemeOrThrow({ ...buildThemeInput(), name: "Harbour" }, "the saved theme"),
    );
    preferences.setTheme({ kind: "preset", id: "midnight" });
    renderPage(preferences);

    const mine = screen.getByRole("radio", { name: "Your theme: Harbour" });
    expect(mine).not.toBeChecked();
    await userEvent.click(mine);

    expect(preferences.store.getState().theme).toEqual({ kind: "custom" });
    expect(screen.getByRole("radio", { name: "Your theme: Harbour" })).toBeChecked();
  });

  it("lists no custom theme until one is saved", () => {
    renderPage();

    expect(screen.queryByRole("radio", { name: /Your theme/ })).toBeNull();
  });
});
