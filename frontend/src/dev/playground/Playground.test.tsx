import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { getThemePreset, THEME_PRESETS, type ThemeV1 } from "../../domain/theme";
import { setPreferredColorScheme } from "../../test/match-media";
import { Playground } from "./Playground";
import { parsePlaygroundSelection } from "./playground-selection";

function renderPlayground(search: string) {
  return render(<Playground selection={parsePlaygroundSelection(search)} />);
}

// Each board is a named group; the selects' option groups are groups too, so boards are
// looked up inside their list.
function boardNames(): readonly string[] {
  const boards = screen.getByRole("list", { name: /^\d+ boards?$/ });
  return within(boards)
    .getAllByRole("group")
    .map((board) => board.getAttribute("aria-label") ?? "");
}

// The page's theme root has no role or name, so it is found by its test id (TY740): the
// first one is the page's, the others the boards'.
function pageTheme(): HTMLElement {
  const [page] = screen.getAllByTestId("theme-root");
  if (page === undefined) {
    throw new Error("The playground renders no theme root.");
  }
  return page;
}

function expectPageWears(theme: ThemeV1): void {
  expect(pageTheme().style.getPropertyValue("--theme-ui-surface")).toBe(
    theme.ui.surface,
  );
  expect(pageTheme().style.getPropertyValue("--theme-board-bed")).toBe(theme.board.bed);
}

describe("Playground", () => {
  it("names itself as the board playground", () => {
    renderPlayground("");

    expect(
      screen.getByRole("heading", { level: 1, name: "Board playground" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("main")).toBeInTheDocument();
    expect(screen.getByRole("form", { name: "Boards to show" })).toBeInTheDocument();
  });

  it("shows the opening in all six presets side by side by default", () => {
    renderPlayground("");

    expect(screen.getByRole("heading", { level: 2, name: "6 boards" })).toBeVisible();
    expect(boardNames()).toEqual(
      THEME_PRESETS.map((preset) => `opening in ${preset.theme.name}`),
    );
  });

  it("shows one fixture in one preset, with its description", () => {
    renderPlayground("?fixture=bear-off&preset=midnight");

    expect(boardNames()).toEqual(["bear-off in Midnight"]);
    expect(screen.getByRole("heading", { level: 2, name: "1 board" })).toBeVisible();
    expect(
      within(screen.getByRole("list", { name: "1 board" })).getByRole("listitem"),
    ).toHaveTextContent(/bear-off in Midnight: White, with six checkers off/);
  });

  it("shows the drawing cases alone in one preset", () => {
    renderPlayground("?fixture=drawing-cases&preset=nordic-minimal");

    expect(boardNames()).toEqual([
      "opening in Nordic Minimal",
      "bear-off in Nordic Minimal",
      "on-the-bar in Nordic Minimal",
      "tall-stack in Nordic Minimal",
      "all-borne-off in Nordic Minimal",
    ]);
  });

  it("draws each board in its own preset, with the board's overlay", () => {
    renderPlayground("?fixture=on-the-bar");
    const board = screen.getByRole("group", { name: "on-the-bar in Walnut & Brass" });

    expect(within(board).getAllByRole("button")).toHaveLength(27);
    expect(
      within(board).getByRole("button", {
        name: "Bar: 2 White checkers and 1 Black checker",
      }),
    ).toBeVisible();
  });

  it("draws the boards from Black's side when the URL says so", () => {
    renderPlayground("?fixture=opening&preset=midnight&viewer=black&home=left");
    const board = screen.getByRole("group", { name: "opening in Midnight" });

    expect(
      within(board).getByRole("button", { name: "Point 6: 5 Black checkers" }),
    ).toBeVisible();
    expect(
      within(board).getByRole("button", { name: "Point 19: 5 White checkers" }),
    ).toBeVisible();
  });
});

describe("the playground's theme and notices", () => {
  it("wears the selected preset around the boards", () => {
    renderPlayground("?preset=high-contrast");

    expectPageWears(getThemePreset("high-contrast").theme);
  });

  it("wears Classic Tournament around all presets when the system is light", () => {
    renderPlayground("?preset=all");

    expectPageWears(getThemePreset("classic-tournament").theme);
  });

  it("wears Midnight around all presets when the system is dark", () => {
    setPreferredColorScheme("dark");

    renderPlayground("?preset=all");

    expectPageWears(getThemePreset("midnight").theme);
  });

  it("lists what the URL asked for and the page could not show", () => {
    renderPlayground("?fixture=nope&viewer=red");
    const notices = screen.getByRole("list", { name: "Notices" });

    expect(
      within(notices)
        .getAllByRole("listitem")
        .map((item) => item.textContent),
    ).toEqual([
      'Unknown fixture "nope": showing opening.',
      'Unknown viewer "red": showing White at the bottom.',
    ]);
    expect(boardNames()).toHaveLength(6);
  });

  it("lists no notices when the URL is understood", () => {
    renderPlayground("?fixture=bear-off");

    expect(screen.queryByRole("list", { name: "Notices" })).not.toBeInTheDocument();
  });
});
