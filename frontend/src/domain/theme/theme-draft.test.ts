import fc from "fast-check";
import { describe, expect, it } from "vitest";

import { themeArb } from "../../test/arbitraries/theme";
import { buildThemeInput } from "../../test/builders/theme";
import {
  deriveCustomTheme,
  defaultBackground,
  fieldOf,
  isDraftDirty,
  isDraftSaveable,
  startThemeDraft,
  type ThemeDraft,
  type ThemeDraftAction,
  themeDraftReducer,
} from "./theme-draft";
import { THEME_PRESETS } from "./theme-presets";
import {
  BACKGROUND_KINDS,
  parseTheme,
  parseThemeOrThrow,
  THEME_NAME_MAX_LENGTH,
  type ThemeV1,
} from "./theme-schema";

const THEME = parseThemeOrThrow(buildThemeInput(), "the test theme");

function gradientTheme(stops: readonly string[]): ThemeV1 {
  return parseThemeOrThrow(
    { ...buildThemeInput(), background: { kind: "gradient", angle: 90, stops } },
    "a gradient theme",
  );
}

function run(start: ThemeDraft, ...actions: readonly ThemeDraftAction[]): ThemeDraft {
  return actions.reduce(themeDraftReducer, start);
}

function edit(path: readonly (string | number)[], text: string): ThemeDraftAction {
  return { type: "edit", path, text };
}

describe("startThemeDraft", () => {
  it("starts from a theme, with nothing edited", () => {
    const draft = startThemeDraft(THEME);

    expect(draft.theme).toBe(THEME);
    expect(draft.initial).toBe(THEME);
    expect(draft.fields).toEqual({});
    expect(isDraftSaveable(draft)).toBe(true);
    expect(isDraftDirty(draft)).toBe(false);
  });
});

describe("edit", () => {
  it("replaces a colour that is valid, and remembers what was typed", () => {
    const draft = run(startThemeDraft(THEME), edit(["ui", "text"], "#112233"));

    expect(draft.theme.ui.text).toBe("#112233");
    expect(fieldOf(draft, ["ui", "text"])).toEqual({ text: "#112233", message: null });
    expect(isDraftDirty(draft)).toBe(true);
  });

  it("accepts upper case and stores lower case, keeping the text as typed", () => {
    const draft = run(startThemeDraft(THEME), edit(["points", "odd"], "#ABCDEF"));

    expect(draft.theme.points.odd).toBe("#abcdef");
    expect(fieldOf(draft, ["points", "odd"])?.text).toBe("#ABCDEF");
  });

  it.each([
    ["too short", "#12"],
    ["a name", "red"],
    ["a function", "rgb(0 0 0)"],
    ["no hash", "112233"],
    ["empty", ""],
  ])(
    "keeps the last valid colour for a hex field that is %s, and names the field",
    (_name, text) => {
      const draft = run(startThemeDraft(THEME), edit(["ui", "accent"], text));

      expect(draft.theme).toBe(THEME);
      expect(fieldOf(draft, ["ui", "accent"])?.text).toBe(text);
      expect(fieldOf(draft, ["ui", "accent"])?.message).toContain(
        "expected a hex colour such as #1a2b3c",
      );
      expect(isDraftSaveable(draft)).toBe(false);
    },
  );

  it("clears the problem when the text becomes valid", () => {
    const draft = run(
      startThemeDraft(THEME),
      edit(["ui", "accent"], "#12"),
      edit(["ui", "accent"], "#123456"),
    );

    expect(draft.theme.ui.accent).toBe("#123456");
    expect(fieldOf(draft, ["ui", "accent"])?.message).toBeNull();
    expect(isDraftSaveable(draft)).toBe(true);
  });

  it("keeps each field's problem apart", () => {
    const draft = run(
      startThemeDraft(THEME),
      edit(["ui", "accent"], "#12"),
      edit(["ui", "text"], "bad"),
      edit(["ui", "accent"], "#123456"),
    );

    expect(fieldOf(draft, ["ui", "accent"])?.message).toBeNull();
    expect(fieldOf(draft, ["ui", "text"])?.message).not.toBeNull();
    expect(isDraftSaveable(draft)).toBe(false);
  });

  it("edits a nested colour and a marker shape", () => {
    const draft = run(
      startThemeDraft(THEME),
      edit(["checkers", "white", "marker", "color"], "#ff0000"),
      edit(["checkers", "white", "marker", "shape"], "diamond"),
    );

    expect(draft.theme.checkers.white.marker).toEqual({
      shape: "diamond",
      color: "#ff0000",
    });
  });

  it("refuses a marker shape that does not exist, naming it", () => {
    const draft = run(
      startThemeDraft(THEME),
      edit(["checkers", "black", "marker", "shape"], "star"),
    );

    expect(fieldOf(draft, ["checkers", "black", "marker", "shape"])?.message).toContain(
      "expected one of none, dot, ring, cross, diamond",
    );
  });

  it("renames the theme, trimmed in the theme and as typed in the field", () => {
    const draft = run(startThemeDraft(THEME), edit(["name"], "My new "));

    expect(draft.theme.name).toBe("My new");
    expect(fieldOf(draft, ["name"])?.text).toBe("My new ");
  });

  it.each([
    ["empty", ""],
    ["blank", "   "],
    ["too long", "x".repeat(THEME_NAME_MAX_LENGTH + 1)],
  ])("refuses a name that is %s", (_name, text) => {
    const draft = run(startThemeDraft(THEME), edit(["name"], text));

    expect(draft.theme.name).toBe(THEME.name);
    expect(fieldOf(draft, ["name"])?.message).toContain("expected a name of 1 to 40");
  });

  it("edits the number fields of a gradient and a pattern as numbers", () => {
    const gradient = run(
      startThemeDraft(gradientTheme(["#111111", "#222222"])),
      edit(["background", "angle"], "200"),
    );
    const pattern = run(
      startThemeDraft(THEME),
      { type: "set-background-kind", kind: "pattern" },
      edit(["background", "size"], "32"),
    );

    expect(gradient.theme.background).toMatchObject({ angle: 200 });
    expect(pattern.theme.background).toMatchObject({ kind: "pattern", size: 32 });
  });

  it.each([
    ["out of range", "400"],
    ["not a whole number", "12.5"],
    ["not a number", "abc"],
    ["empty", ""],
  ])("refuses a gradient angle that is %s, naming background.angle", (_name, text) => {
    const draft = run(
      startThemeDraft(gradientTheme(["#111111", "#222222"])),
      edit(["background", "angle"], text),
    );

    expect(draft.theme.background).toMatchObject({ angle: 90 });
    expect(fieldOf(draft, ["background", "angle"])?.message).toContain(
      "expected a whole number of degrees from 0 to 359",
    );
  });

  it("edits one stop of a gradient", () => {
    const draft = run(
      startThemeDraft(gradientTheme(["#111111", "#222222"])),
      edit(["background", "stops", 1], "#333333"),
    );

    expect(draft.theme.background).toMatchObject({ stops: ["#111111", "#333333"] });
  });

  it("names the stop that is refused", () => {
    const draft = run(
      startThemeDraft(gradientTheme(["#111111", "#222222"])),
      edit(["background", "stops", 0], "nope"),
    );

    expect(fieldOf(draft, ["background", "stops", 0])?.message).toContain(
      "expected a hex colour",
    );
  });
});

describe("set-background-kind", () => {
  it.each(BACKGROUND_KINDS)("switches to a %s background, a valid one", (kind) => {
    const draft = run(startThemeDraft(gradientTheme(["#111111", "#222222"])), {
      type: "set-background-kind",
      kind,
    });

    expect(draft.theme.background.kind).toBe(kind);
    expect(parseTheme(draft.theme).ok).toBe(true);
  });

  it("seeds the new background from the current one's base colour", () => {
    const draft = run(startThemeDraft(THEME), {
      type: "set-background-kind",
      kind: "image",
    });

    expect(draft.theme.background).toEqual({
      kind: "image",
      image: "felt",
      color: "#d9d4c7",
    });
  });

  it("leaves the draft as it is when the kind does not change", () => {
    const draft = startThemeDraft(THEME);

    expect(
      themeDraftReducer(draft, { type: "set-background-kind", kind: "solid" }),
    ).toBe(draft);
  });

  it("forgets the typed text of the background fields, and keeps the others", () => {
    const draft = run(
      startThemeDraft(gradientTheme(["#111111", "#222222"])),
      edit(["background", "stops", 0], "nope"),
      edit(["ui", "text"], "#101010"),
      { type: "set-background-kind", kind: "solid" },
    );

    expect(fieldOf(draft, ["background", "stops", 0])).toBeUndefined();
    expect(fieldOf(draft, ["ui", "text"])?.text).toBe("#101010");
    expect(isDraftSaveable(draft)).toBe(true);
  });
});

describe("defaultBackground", () => {
  it.each(BACKGROUND_KINDS)("makes a valid %s background for any theme", (kind) => {
    fc.assert(
      fc.property(themeArb, (theme) => {
        const background = defaultBackground(kind, theme);

        expect(parseTheme({ ...theme, background }).ok).toBe(true);
        expect(background.kind).toBe(kind);
      }),
      { numRuns: 25 },
    );
  });
});

describe("gradient stops", () => {
  it("adds a stop that copies the last one, up to five", () => {
    const draft = run(
      startThemeDraft(gradientTheme(["#111111", "#222222"])),
      { type: "add-stop" },
      { type: "add-stop" },
      { type: "add-stop" },
      { type: "add-stop" },
    );

    expect(draft.theme.background).toMatchObject({
      stops: ["#111111", "#222222", "#222222", "#222222", "#222222"],
    });
  });

  it("removes a stop, down to two", () => {
    const draft = run(
      startThemeDraft(gradientTheme(["#111111", "#222222", "#333333"])),
      { type: "remove-stop", index: 0 },
      { type: "remove-stop", index: 0 },
    );

    expect(draft.theme.background).toMatchObject({ stops: ["#222222", "#333333"] });
  });

  it("forgets the typed text of the stops, whose indexes moved", () => {
    const draft = run(
      startThemeDraft(gradientTheme(["#111111", "#222222", "#333333"])),
      edit(["background", "stops", 2], "bad"),
      { type: "remove-stop", index: 0 },
    );

    expect(fieldOf(draft, ["background", "stops", 2])).toBeUndefined();
  });

  it("does nothing for a background that is not a gradient", () => {
    const draft = startThemeDraft(THEME);

    expect(themeDraftReducer(draft, { type: "add-stop" })).toBe(draft);
    expect(themeDraftReducer(draft, { type: "remove-stop", index: 0 })).toBe(draft);
  });

  it("does nothing past the bounds, and for a stop that is not there", () => {
    const five = startThemeDraft(gradientTheme(Array(5).fill("#444444")));
    const two = startThemeDraft(gradientTheme(["#111111", "#222222"]));

    expect(themeDraftReducer(five, { type: "add-stop" })).toBe(five);
    expect(themeDraftReducer(two, { type: "remove-stop", index: 0 })).toBe(two);
    expect(themeDraftReducer(two, { type: "remove-stop", index: 7 })).toBe(two);
  });
});

describe("load and reset", () => {
  it("loads another theme as both the start and the current one", () => {
    const other = THEME_PRESETS[2]?.theme ?? THEME;
    const draft = run(startThemeDraft(THEME), edit(["ui", "text"], "bad"), {
      type: "load",
      theme: other,
    });

    expect(draft.theme).toBe(other);
    expect(draft.initial).toBe(other);
    expect(draft.fields).toEqual({});
    expect(isDraftDirty(draft)).toBe(false);
  });

  it("returns to the starting theme, forgetting every edit", () => {
    const draft = run(
      startThemeDraft(THEME),
      edit(["ui", "text"], "#123456"),
      edit(["ui", "accent"], "bad"),
      { type: "reset" },
    );

    expect(draft.theme).toBe(THEME);
    expect(draft.fields).toEqual({});
    expect(isDraftSaveable(draft)).toBe(true);
    expect(isDraftDirty(draft)).toBe(false);
  });
});

describe("isDraftDirty", () => {
  it("is false again when an edit is undone by hand", () => {
    const draft = run(
      startThemeDraft(THEME),
      edit(["ui", "text"], "#123456"),
      edit(["ui", "text"], THEME.ui.text),
    );

    expect(isDraftDirty(draft)).toBe(false);
  });
});

describe("deriveCustomTheme", () => {
  it.each(THEME_PRESETS)(
    "names a copy of $theme.name as custom, within the limit",
    (preset) => {
      const copy = deriveCustomTheme(preset.theme);

      expect(copy.name).toBe(`${preset.theme.name} (custom)`);
      expect(copy.name.length).toBeLessThanOrEqual(THEME_NAME_MAX_LENGTH);
      expect({ ...copy, name: preset.theme.name }).toEqual(preset.theme);
    },
  );

  it("does not stack the suffix", () => {
    const once = deriveCustomTheme(THEME);

    expect(deriveCustomTheme(once).name).toBe(once.name);
  });

  it("cuts a long name to fit, keeping the suffix", () => {
    const long = parseThemeOrThrow(
      { ...buildThemeInput(), name: "A".repeat(THEME_NAME_MAX_LENGTH) },
      "a theme with the longest name",
    );

    const copy = deriveCustomTheme(long);

    expect(copy.name).toHaveLength(THEME_NAME_MAX_LENGTH);
    expect(copy.name.endsWith(" (custom)")).toBe(true);
  });
});
