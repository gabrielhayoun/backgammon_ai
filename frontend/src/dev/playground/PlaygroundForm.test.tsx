import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { THEME_PRESETS } from "../../domain/theme";
import { parsePlaygroundSelection } from "./playground-selection";
import { PlaygroundForm } from "./PlaygroundForm";

// The form alone, without the boards: rendering every fixture in every preset to check a
// select's first value would take seconds.
function renderForm(search: string) {
  return render(<PlaygroundForm selection={parsePlaygroundSelection(search)} />);
}

describe("the playground's form", () => {
  it("is a GET form that loads the page again with the chosen values", () => {
    renderForm("");
    const form = screen.getByRole("form", { name: "Boards to show" });

    expect(form).toHaveAttribute("method", "get");
    expect(within(form).getByRole("button", { name: "Show" })).toHaveAttribute(
      "type",
      "submit",
    );
  });

  it("starts on the URL's selection", () => {
    renderForm("?fixture=tall-stack&preset=nordic-minimal&viewer=black&home=left");

    expect(screen.getByRole("form", { name: "Boards to show" })).toHaveFormValues({
      fixture: "tall-stack",
      preset: "nordic-minimal",
      viewer: "black",
      home: "left",
    });
  });

  it("starts on all fixtures and all presets when the URL asks for them", () => {
    renderForm("?fixture=all&preset=all");

    expect(screen.getByRole("form", { name: "Boards to show" })).toHaveFormValues({
      fixture: "all",
      preset: "all",
      viewer: "white",
      home: "right",
    });
  });

  it("offers all fixtures, each group, every fixture in its group, and every preset", () => {
    renderForm("");
    const fixtures = screen.getByRole("combobox", { name: "Fixture" });
    const presets = screen.getByRole("combobox", { name: "Preset" });

    expect(
      within(fixtures)
        .getAllByRole("option")
        .slice(0, 3)
        .map((option) => option.textContent),
    ).toEqual(["All fixtures", "All drawing cases", "All engine goldens"]);
    expect(within(fixtures).getAllByRole("option")).toHaveLength(3 + 66);
    expect(
      within(fixtures)
        .getAllByRole("group")
        .map((group) => group.getAttribute("label")),
    ).toEqual(["Drawing cases", "Engine goldens"]);
    expect(
      within(presets)
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual(["All presets", ...THEME_PRESETS.map((preset) => preset.theme.name)]);
  });

  it("offers both viewers and both home sides", () => {
    renderForm("");

    expect(
      within(screen.getByRole("combobox", { name: "Viewer" }))
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual(["White", "Black"]);
    expect(
      within(screen.getByRole("combobox", { name: "Home side" }))
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual(["Right", "Left"]);
  });
});
