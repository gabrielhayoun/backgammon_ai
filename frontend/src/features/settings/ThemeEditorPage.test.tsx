import { fireEvent, render, screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  decodeThemeLink,
  encodeThemeLink,
  formatThemeJson,
  getThemePreset,
  parseTheme,
  parseThemeOrThrow,
  simulateTheme,
  type ThemeParseResult,
} from "../../domain/theme";
import { Preferences } from "../../shared/preferences";
import { ThemeProvider } from "../../shared/theme";
import { buildThemeInput } from "../../test/builders/theme";
import { setPreferredColorScheme } from "../../test/match-media";
import { MemoryStorage } from "../../test/memory-storage";
import { ThemeEditorPage } from "./ThemeEditorPage";

const SHARE_BASE = "http://localhost:3000/settings/theme";
const CLASSIC = getThemePreset("classic-tournament").theme;
const MIDNIGHT = getThemePreset("midnight").theme;

interface EditorOptions {
  readonly preferences?: Preferences;
  readonly imported?: ThemeParseResult | null;
}

function renderEditor({ preferences, imported = null }: EditorOptions = {}) {
  const prefs = preferences ?? new Preferences(new MemoryStorage());
  render(
    <ThemeProvider theme={CLASSIC}>
      <ThemeEditorPage preferences={prefs} shareBase={SHARE_BASE} imported={imported} />
    </ThemeProvider>,
  );
  return prefs;
}

/** The variable the preview's own theme root sets: the editor's page keeps another. */
function previewVariable(name: string): string {
  const figure = screen.getByRole("figure");
  return within(figure).getByTestId("theme-root").style.getPropertyValue(name);
}

function pageVariable(name: string): string {
  const root = screen.getAllByTestId("theme-root")[0];
  return root?.style.getPropertyValue(name) ?? "";
}

function field(name: string): HTMLInputElement {
  const input = screen.getByRole("textbox", { name });
  if (!(input instanceof HTMLInputElement)) {
    throw new Error(`${name} is not an input.`);
  }
  return input;
}

async function typeInto(name: string, text: string): Promise<void> {
  const input = field(name);
  await userEvent.clear(input);
  await userEvent.type(input, text);
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("ThemeEditorPage: starting", () => {
  it("starts from the theme the page wears, as a custom copy", () => {
    renderEditor();

    expect(
      screen.getByRole("heading", { level: 1, name: "Theme editor" }),
    ).toBeVisible();
    expect(field("Theme name")).toHaveValue("Classic Tournament (custom)");
    expect(field("Panel surface")).toHaveValue(CLASSIC.ui.surface);
    expect(screen.getByRole("combobox", { name: "Start from" })).toHaveValue(
      "classic-tournament",
    );
  });

  it("starts from Midnight when the system is dark and nothing is chosen", () => {
    setPreferredColorScheme("dark");
    renderEditor();

    expect(field("Panel surface")).toHaveValue(MIDNIGHT.ui.surface);
    expect(screen.getByRole("combobox", { name: "Start from" })).toHaveValue(
      "midnight",
    );
  });

  it("starts from the preset the player chose", () => {
    const preferences = new Preferences(null);
    preferences.setTheme({ kind: "preset", id: "walnut-and-brass" });

    renderEditor({ preferences });

    expect(field("Theme name")).toHaveValue("Walnut & Brass (custom)");
  });

  it("starts from the saved theme, which it offers", () => {
    const saved = parseThemeOrThrow(
      { ...buildThemeInput(), name: "Harbour" },
      "the saved theme",
    );
    const preferences = new Preferences(null);
    preferences.saveCustomTheme(saved);

    renderEditor({ preferences });

    expect(field("Theme name")).toHaveValue("Harbour");
    expect(screen.getByRole("combobox", { name: "Start from" })).toHaveValue("saved");
    expect(screen.getByRole("option", { name: "Your saved theme" })).toBeVisible();
  });

  it("starts from a theme the address carried, and says so", () => {
    const opened = parseThemeOrThrow(
      { ...buildThemeInput(), name: "From a friend" },
      "the opened theme",
    );

    renderEditor({ imported: { ok: true, theme: opened } });

    expect(field("Theme name")).toHaveValue("From a friend");
    expect(screen.getByText(/Opened “From a friend” from a link\./)).toBeVisible();
    expect(screen.getByRole("combobox", { name: "Start from" })).toHaveValue(
      "imported",
    );
  });

  it("lists why a link was refused, and starts from the usual theme", () => {
    renderEditor({
      imported: {
        ok: false,
        issues: [{ path: "ui.text", message: "is missing" }],
      },
    });

    const alert = screen.getByRole("alert");
    expect(within(alert).getByText("ui.text")).toBeVisible();
    expect(alert).toHaveTextContent("is missing");
    expect(field("Theme name")).toHaveValue("Classic Tournament (custom)");
  });

  it("restarts from a preset chosen in Start from", async () => {
    renderEditor();

    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Start from" }),
      "Midnight",
    );

    expect(field("Theme name")).toHaveValue("Midnight (custom)");
    expect(field("Panel surface")).toHaveValue(MIDNIGHT.ui.surface);
  });
});

describe("ThemeEditorPage: editing and the preview", () => {
  it("lists every colour token in its group", () => {
    renderEditor();

    for (const group of [
      "Interface",
      "Board",
      "Points",
      "Checkers",
      "Dice",
      "Doubling cube",
      "Page background",
    ]) {
      expect(screen.getByRole("group", { name: group })).toBeVisible();
    }
    expect(screen.getAllByRole("textbox", { name: /./ }).length).toBeGreaterThan(29);
    expect(screen.getByLabelText("Text, colour picker")).toBeVisible();
  });

  it("re-draws the preview at once, and leaves the page's own theme alone", async () => {
    renderEditor();
    expect(previewVariable("--theme-ui-text")).toBe(CLASSIC.ui.text);

    await typeInto("Text", "#112233");

    expect(previewVariable("--theme-ui-text")).toBe("#112233");
    expect(pageVariable("--theme-ui-text")).toBe(CLASSIC.ui.text);
  });

  it("edits a colour with the picker too, and shows it in the hex field", () => {
    renderEditor();

    fireEvent.change(screen.getByLabelText("Odd points, colour picker"), {
      target: { value: "#ff0000" },
    });

    expect(previewVariable("--theme-points-odd")).toBe("#ff0000");
    expect(field("Odd points")).toHaveValue("#ff0000");
  });

  it("accepts a colour in upper case", async () => {
    renderEditor();

    await typeInto("Even points", "#ABCDEF");

    expect(previewVariable("--theme-points-even")).toBe("#abcdef");
  });

  it("names the field that holds an invalid value, and keeps the last valid colour", async () => {
    renderEditor();

    await typeInto("White checker fill", "#12");

    expect(field("White checker fill")).toHaveAttribute("aria-invalid", "true");
    expect(field("White checker fill")).toHaveValue("#12");
    expect(field("White checker fill")).toHaveAccessibleDescription(
      'White checker fill: expected a hex colour such as #1a2b3c, got "#12"',
    );
    expect(previewVariable("--theme-checkers-white-fill")).toBe(
      CLASSIC.checkers.white.fill,
    );
    expect(screen.getByLabelText("White checker fill, colour picker")).toHaveValue(
      CLASSIC.checkers.white.fill,
    );
  });

  it("refuses the name when it is empty", async () => {
    renderEditor();

    await userEvent.clear(field("Theme name"));

    expect(field("Theme name")).toHaveAccessibleDescription(
      /Theme name: expected a name of 1 to 40 characters/,
    );
  });

  it("changes a checker's marker shape", async () => {
    renderEditor();

    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "White checker marker shape" }),
      "Diamond",
    );

    expect(
      screen.getByRole("combobox", { name: "White checker marker shape" }),
    ).toHaveValue("diamond");
    expect(
      within(screen.getByRole("figure")).getByRole("group", { name: "Preview board" }),
    ).toBeInTheDocument();
  });

  it("switches the background kind, and edits the gradient", async () => {
    renderEditor();

    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Background kind" }),
      "Gradient",
    );

    expect(field("Gradient angle")).toHaveValue("135");
    expect(field("Gradient colour 1")).toBeVisible();
    expect(field("Gradient colour 2")).toBeVisible();
    expect(previewVariable("--theme-background")).toContain("linear-gradient(135deg");

    await typeInto("Gradient angle", "90");
    expect(previewVariable("--theme-background")).toContain("linear-gradient(90deg");

    await userEvent.click(
      screen.getByRole("button", { name: "Add a gradient colour" }),
    );
    expect(field("Gradient colour 3")).toBeVisible();
    await userEvent.click(
      screen.getByRole("button", { name: "Remove gradient colour 3" }),
    );
    expect(screen.queryByRole("textbox", { name: "Gradient colour 3" })).toBeNull();
    // Two colours is the least a gradient has.
    expect(
      screen.getByRole("button", { name: "Remove gradient colour 1" }),
    ).toBeDisabled();
    await userEvent.click(
      screen.getByRole("button", { name: "Add a gradient colour" }),
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Remove gradient colour 1" }),
    );
    expect(screen.queryByRole("textbox", { name: "Gradient colour 3" })).toBeNull();
  });

  it("refuses a gradient angle out of range, naming it", async () => {
    renderEditor();
    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Background kind" }),
      "Gradient",
    );

    await typeInto("Gradient angle", "400");

    expect(field("Gradient angle")).toHaveAccessibleDescription(
      /Gradient angle: expected a whole number of degrees from 0 to 359/,
    );
  });

  it("edits a pattern and a texture", async () => {
    renderEditor();
    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Background kind" }),
      "Pattern",
    );

    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Pattern" }),
      "Stripes",
    );
    await typeInto("Pattern size", "24");
    await typeInto("Pattern ink", "#102030");
    expect(previewVariable("--theme-background")).toContain(
      "repeating-linear-gradient",
    );

    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Background kind" }),
      "Texture",
    );
    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Texture" }),
      "Walnut",
    );
    expect(previewVariable("--theme-background")).toContain("url(");
    await typeInto("Texture tint", "#445566");
    expect(previewVariable("--theme-background")).toContain("#445566");

    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Background kind" }),
      "Solid colour",
    );
    await typeInto("Background colour", "#778899");
    expect(previewVariable("--theme-background")).toBe("#778899");
  });
});

describe("ThemeEditorPage: contrast warnings", () => {
  it("says every check passes for a preset", () => {
    renderEditor();

    expect(screen.getByText(/^All \d+ checks pass\.$/)).toBeVisible();
    expect(screen.queryByRole("list", { name: "Contrast warnings" })).toBeNull();
  });

  it("lists a failing pair with its ratio, its minimum and its tokens", async () => {
    renderEditor();

    await typeInto("Text", CLASSIC.ui.surface);

    const warnings = screen.getByRole("list", { name: "Contrast warnings" });
    const item = within(warnings)
      .getAllByRole("listitem")
      .find((candidate) => candidate.textContent.includes("UI text on surfaces"));
    expect(item).toHaveTextContent("Fails: UI text on surfaces");
    expect(item).toHaveTextContent("Ratio 1.00:1, needs 4.50:1.");
    expect(item).toHaveTextContent("Text (ui.text) on Panel surface (ui.surface)");
    expect(screen.getByText(/checks fail\.$/)).toBeVisible();
  });

  it("keeps the passing checks in a disclosure", () => {
    renderEditor();

    expect(screen.getByText(/^Checks that pass \(\d+\)$/)).toBeVisible();
    expect(
      screen.getByRole("list", { name: "Contrast checks that pass", hidden: true }),
    ).toBeInTheDocument();
  });

  it("checks the enhanced level on request: Classic Tournament does not reach 7:1", async () => {
    renderEditor();

    await userEvent.click(
      screen.getByRole("radio", { name: /^Enhanced: 7:1 for everything$/ }),
    );

    const warnings = screen.getByRole("list", { name: "Contrast warnings" });
    expect(warnings).toHaveTextContent("needs 7.00:1");
    expect(screen.getByRole("radio", { name: /^Standard/ })).not.toBeChecked();
  });

  it("judges the theme as edited, not as simulated", async () => {
    renderEditor();
    await userEvent.click(screen.getByRole("radio", { name: "Greyscale" }));

    expect(screen.getByText(/^All \d+ checks pass\.$/)).toBeVisible();
  });
});

describe("ThemeEditorPage: colour-blind simulation", () => {
  it("draws the preview through a simulation, and the page not at all", async () => {
    renderEditor();
    const normal = previewVariable("--theme-points-odd");

    await userEvent.click(screen.getByRole("radio", { name: "Protanopia (no red)" }));

    const expected = simulateTheme(
      parseThemeOrThrow(JSON.parse(JSON.stringify(CLASSIC)), "classic"),
      "protanopia",
    ).points.odd;
    expect(previewVariable("--theme-points-odd")).toBe(expected);
    expect(previewVariable("--theme-points-odd")).not.toBe(normal);
    expect(pageVariable("--theme-points-odd")).toBe(CLASSIC.points.odd);
    expect(screen.getByRole("figure")).toHaveAccessibleName(
      /“Classic Tournament \(custom\)”, as seen with protanopia/,
    );
  });

  it.each([
    ["Deuteranopia (no green)", "deuteranopia"],
    ["Tritanopia (no blue)", "tritanopia"],
    ["Greyscale", "greyscale"],
  ] as const)("offers %s", async (name, vision) => {
    renderEditor();

    await userEvent.click(screen.getByRole("radio", { name }));

    expect(screen.getByRole("figure")).toHaveAccessibleName(
      new RegExp(`as seen with ${vision}`),
    );
  });

  it("goes back to normal vision", async () => {
    renderEditor();
    await userEvent.click(screen.getByRole("radio", { name: "Greyscale" }));

    await userEvent.click(screen.getByRole("radio", { name: "Normal vision" }));

    expect(previewVariable("--theme-points-odd")).toBe(CLASSIC.points.odd);
  });
});

describe("ThemeEditorPage: saving", () => {
  it("saves the draft as the player's theme, and says so", async () => {
    const preferences = renderEditor();
    await typeInto("Text", "#112233");
    expect(screen.getByText("Unsaved changes.")).toBeVisible();

    await userEvent.click(screen.getByRole("button", { name: "Save theme" }));

    const state = preferences.store.getState();
    expect(state.theme).toEqual({ kind: "custom" });
    expect(state.customTheme?.ui.text).toBe("#112233");
    expect(state.customTheme?.name).toBe("Classic Tournament (custom)");
    expect(screen.getByText("Saved: this theme applies everywhere.")).toBeVisible();
  });

  it("keeps the theme in the storage", async () => {
    const storage = new MemoryStorage();
    renderEditor({ preferences: new Preferences(storage) });

    await userEvent.click(screen.getByRole("button", { name: "Save theme" }));

    expect(new Preferences(storage).store.getState().customTheme?.name).toBe(
      "Classic Tournament (custom)",
    );
  });

  it("saves a theme that has contrast warnings, which stay listed", async () => {
    const preferences = renderEditor();
    await typeInto("Text", CLASSIC.ui.surface);

    await userEvent.click(screen.getByRole("button", { name: "Save theme" }));

    expect(preferences.store.getState().customTheme?.ui.text).toBe(CLASSIC.ui.surface);
    expect(screen.getByRole("list", { name: "Contrast warnings" })).toBeVisible();
  });

  it("will not save while a field is invalid, and names the field", async () => {
    const preferences = renderEditor();
    await typeInto("Accent", "nope");
    await typeInto("Cube value", "#zz");

    const save = screen.getByRole("button", { name: "Save theme" });
    expect(save).toBeDisabled();
    expect(save).toHaveAccessibleDescription(
      "Fix these fields to save: Accent, Cube value.",
    );
    expect(preferences.store.getState().customTheme).toBeNull();

    await typeInto("Accent", "#123456");
    await typeInto("Cube value", "#654321");
    expect(save).toBeEnabled();
  });

  it("says the draft has changes again after an edit that follows a save", async () => {
    renderEditor();
    await userEvent.click(screen.getByRole("button", { name: "Save theme" }));

    await typeInto("Border", "#010203");

    expect(screen.getByText("Unsaved changes.")).toBeVisible();
  });

  it("resets to the theme it started from", async () => {
    renderEditor();
    const reset = screen.getByRole("button", { name: "Reset" });
    expect(reset).toBeDisabled();
    await typeInto("Text", "#112233");
    expect(reset).toBeEnabled();

    await userEvent.click(reset);

    expect(field("Text")).toHaveValue(CLASSIC.ui.text);
    expect(reset).toBeDisabled();
  });
});

describe("ThemeEditorPage: sharing", () => {
  it("shows the link to the theme, in a read-only field", () => {
    renderEditor();

    const link = field("Link to this theme");

    expect(link).toHaveAttribute("readonly");
    expect(link.value.startsWith(`${SHARE_BASE}#theme=v1.`)).toBe(true);
    const payload = link.value.slice(link.value.indexOf("#theme=") + "#theme=".length);
    const decoded = decodeThemeLink(payload);
    expect(decoded.ok && decoded.theme.name).toBe("Classic Tournament (custom)");
  });

  it("copies the link", async () => {
    const user = userEvent.setup();
    renderEditor();

    await user.click(screen.getByRole("button", { name: "Copy link" }));

    expect(await navigator.clipboard.readText()).toBe(
      field("Link to this theme").value,
    );
    expect(await screen.findByText("Link copied.")).toBeVisible();
  });

  it("says so when the browser will not copy", async () => {
    const user = userEvent.setup();
    vi.spyOn(navigator.clipboard, "writeText").mockRejectedValue(
      new DOMException("no"),
    );
    renderEditor();

    await user.click(screen.getByRole("button", { name: "Copy link" }));

    expect(await screen.findByText(/did not copy it: select the link/)).toBeVisible();
  });

  it("downloads the theme as a JSON file named after it", async () => {
    const blobs: Blob[] = [];
    vi.spyOn(URL, "createObjectURL").mockImplementation((blob) => {
      if (blob instanceof Blob) {
        blobs.push(blob);
      }
      return "blob:theme";
    });
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
    const downloads: string[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      downloads.push(this.download);
    });
    renderEditor();
    await typeInto("Theme name", "Harbour Night!");

    await userEvent.click(screen.getByRole("button", { name: "Download JSON" }));

    expect(downloads).toEqual(["harbour-night.theme.json"]);
    const parsed = parseTheme(JSON.parse((await blobs[0]?.text()) ?? "null"));
    expect(parsed.ok && parsed.theme.name).toBe("Harbour Night!");
  });
});

describe("ThemeEditorPage: importing", () => {
  const OTHER = parseThemeOrThrow(
    { ...buildThemeInput(), name: "Imported one" },
    "the imported theme",
  );

  async function paste(text: string): Promise<void> {
    const area = screen.getByRole("textbox", {
      name: "Paste a theme (JSON) or a link",
    });
    await userEvent.click(area);
    await userEvent.paste(text);
    await userEvent.click(screen.getByRole("button", { name: "Import pasted text" }));
  }

  it("loads pasted JSON as the draft, without saving it", async () => {
    const preferences = renderEditor();

    await paste(formatThemeJson(OTHER));

    expect(field("Theme name")).toHaveValue("Imported one");
    expect(field("Panel surface")).toHaveValue(OTHER.ui.surface);
    expect(
      screen.getByText(/Opened “Imported one” from what you imported\./),
    ).toBeVisible();
    expect(screen.getByRole("combobox", { name: "Start from" })).toHaveValue(
      "imported",
    );
    expect(preferences.store.getState().customTheme).toBeNull();
  });

  it("loads a pasted link", async () => {
    renderEditor();

    await paste(`${SHARE_BASE}#theme=${encodeThemeLink(OTHER)}`);

    expect(field("Theme name")).toHaveValue("Imported one");
  });

  it("loads a file", async () => {
    renderEditor();

    await userEvent.upload(
      screen.getByLabelText("Import a theme file"),
      new File([formatThemeJson(OTHER)], "other.theme.json", {
        type: "application/json",
      }),
    );

    expect(await screen.findByDisplayValue("Imported one")).toBeVisible();
  });

  it("refuses a theme that is wrong, listing each failing field", async () => {
    renderEditor();

    await paste(JSON.stringify({ ...buildThemeInput(), ui: { surface: "red" } }));

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("The theme was not imported:");
    expect(within(alert).getByText("ui.surface")).toBeVisible();
    expect(within(alert).getByText("ui.text")).toBeVisible();
    expect(field("Theme name")).toHaveValue("Classic Tournament (custom)");
  });

  it("refuses text that is not a theme", async () => {
    renderEditor();

    await paste("hello");

    expect(screen.getByRole("alert")).toHaveTextContent(
      "is neither a theme link nor theme JSON",
    );
  });

  it("refuses a theme that is far too long, and says how long it may be", async () => {
    renderEditor();

    await paste(`{${" ".repeat(20_000)}}`);

    expect(screen.getByRole("alert")).toHaveTextContent(
      "is longer than 16384 characters",
    );
  });

  it("lists at most ten issues, and counts the rest", async () => {
    renderEditor();

    const wrong = Object.fromEntries(
      Object.entries(buildThemeInput().ui).map(([key]) => [key, "red"]),
    );
    await paste(JSON.stringify({ ...buildThemeInput(), ui: wrong, board: wrong }));

    const alert = screen.getByRole("alert");
    expect(within(alert).getAllByRole("listitem")).toHaveLength(10);
    expect(alert).toHaveTextContent(/and \d+ more\./);
  });

  it("offers the imported theme in Start from, and goes back to it", async () => {
    renderEditor();
    await paste(formatThemeJson(OTHER));
    await typeInto("Theme name", "Changed");

    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Start from" }),
      "Midnight",
    );
    expect(field("Theme name")).toHaveValue("Midnight (custom)");
    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Start from" }),
      "The imported theme",
    );

    expect(field("Theme name")).toHaveValue("Imported one");
  });
});
