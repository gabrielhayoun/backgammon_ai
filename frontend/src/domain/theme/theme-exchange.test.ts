import fc from "fast-check";
import { describe, expect, it } from "vitest";

import { themeArb } from "../../test/arbitraries/theme";
import { buildThemeInput } from "../../test/builders/theme";
import { replaceAt } from "../../test/json";
import { encodeBase64Url } from "./base64url";
import {
  decodeThemeLink,
  encodeThemeLink,
  formatThemeJson,
  parseThemeImport,
  parseThemeJson,
  THEME_JSON_MAX_LENGTH,
  THEME_LINK_MAX_LENGTH,
  themeFromHash,
  themeLinkFragment,
} from "./theme-exchange";
import { THEME_PRESETS } from "./theme-presets";
import {
  parseTheme,
  parseThemeOrThrow,
  THEME_NAME_MAX_LENGTH,
  type ThemeIssue,
  type ThemeParseResult,
  type ThemeV1,
} from "./theme-schema";

const THEME = parseThemeOrThrow(buildThemeInput(), "the test theme");

function issuesOf(result: ThemeParseResult): readonly ThemeIssue[] {
  return result.ok ? [] : result.issues;
}

function linkOf(value: unknown): string {
  return `v1.${encodeBase64Url(new TextEncoder().encode(JSON.stringify(value)))}`;
}

describe("formatThemeJson and parseThemeJson", () => {
  it("writes the theme as readable JSON that parses back to it", () => {
    const json = formatThemeJson(THEME);

    expect(json).toContain('\n  "version": 1,');
    expect(json.endsWith("}\n")).toBe(true);
    expect(parseThemeJson(json)).toEqual({ ok: true, theme: THEME });
  });

  it.each(THEME_PRESETS)("round-trips the $theme.name preset", (preset) => {
    expect(parseThemeJson(formatThemeJson(preset.theme))).toEqual({
      ok: true,
      theme: preset.theme,
    });
  });

  it("accepts a theme written by hand, with upper-case colours", () => {
    const result = parseThemeJson(
      JSON.stringify(replaceAt(buildThemeInput(), ["ui", "text"], "#ABCDEF")),
    );

    expect(result.ok && result.theme.ui.text).toBe("#abcdef");
  });

  it("refuses text that is not JSON", () => {
    expect(issuesOf(parseThemeJson("{ not json"))).toEqual([
      { path: "theme", message: "is not valid JSON" },
    ]);
  });

  it.each([
    ["a number", "42"],
    ["a list", "[]"],
    ["null", "null"],
  ])("refuses JSON that is %s, at the root", (_name, text) => {
    const issues = issuesOf(parseThemeJson(text));

    expect(issues.map((issue) => issue.path)).toEqual(["theme"]);
    expect(issues[0]?.message).toContain("expected an object");
  });

  it("names every failing field of a theme that is wrong", () => {
    const wrong = replaceAt(
      replaceAt(buildThemeInput(), ["ui", "text"], "red"),
      ["points", "odd"],
      "#12",
    );

    expect(issuesOf(parseThemeJson(JSON.stringify(wrong))).map((i) => i.path)).toEqual([
      "ui.text",
      "points.odd",
    ]);
  });

  it("names a field that ThemeV1 does not have", () => {
    const extra = { ...buildThemeInput(), css: "body { display: none }" };

    expect(issuesOf(parseThemeJson(JSON.stringify(extra)))).toEqual([
      { path: "css", message: "is not a ThemeV1 field" },
    ]);
  });

  it("refuses text longer than the bound, before parsing it", () => {
    const padded = `${JSON.stringify(buildThemeInput())}${" ".repeat(THEME_JSON_MAX_LENGTH)}`;

    expect(issuesOf(parseThemeJson(padded))).toEqual([
      {
        path: "theme",
        message: `is longer than ${String(THEME_JSON_MAX_LENGTH)} characters`,
      },
    ]);
  });

  it("accepts text at the bound", () => {
    const json = JSON.stringify(buildThemeInput());
    const exact = `${json}${" ".repeat(THEME_JSON_MAX_LENGTH - json.length)}`;

    expect(parseThemeJson(exact).ok).toBe(true);
  });
});

describe("encodeThemeLink and decodeThemeLink", () => {
  it("writes `v1.` and URL-safe characters only", () => {
    const link = encodeThemeLink(THEME);

    expect(link).toMatch(/^v1\.[A-Za-z0-9_-]+$/);
    expect(link.length).toBeLessThan(THEME_LINK_MAX_LENGTH);
  });

  it("round-trips every valid theme", () => {
    fc.assert(
      fc.property(themeArb, (theme) => {
        expect(decodeThemeLink(encodeThemeLink(theme))).toEqual({ ok: true, theme });
      }),
    );
  });

  it("round-trips names with accents, emoji and symbols (UTF-8)", () => {
    const named = parseThemeOrThrow(
      { ...buildThemeInput(), name: 'Épée & 🎲 "quotes" 日本' },
      "a named theme",
    );

    expect(decodeThemeLink(encodeThemeLink(named))).toEqual({ ok: true, theme: named });
  });

  it("fits the bound for the largest theme there can be", () => {
    const largest: ThemeV1 = parseThemeOrThrow(
      {
        ...buildThemeInput(),
        // Every character of the name escapes to six: the worst case for JSON.
        name: "\u0001".repeat(THEME_NAME_MAX_LENGTH),
        background: {
          kind: "gradient",
          angle: 359,
          stops: ["#ffffff", "#eeeeee", "#dddddd", "#cccccc", "#bbbbbb"],
        },
      },
      "the largest theme",
    );

    const link = encodeThemeLink(largest);

    expect(link.length - "v1.".length).toBeLessThanOrEqual(THEME_LINK_MAX_LENGTH);
    expect(decodeThemeLink(link)).toEqual({ ok: true, theme: largest });
  });

  it.each([
    [
      "a link of another version",
      "v2.abcd",
      "is not a version 1 theme link (it starts with v1.)",
    ],
    [
      "text without a version",
      "abcd",
      "is not a version 1 theme link (it starts with v1.)",
    ],
    ["an empty value", "", "is not a version 1 theme link (it starts with v1.)"],
    ["characters base64url does not have", "v1.ab+/", "is not base64url text"],
    ["a payload of an impossible length", "v1.abcde", "is not base64url text"],
    [
      "bytes that are not UTF-8",
      `v1.${encodeBase64Url(Uint8Array.of(0xff, 0xfe, 0xfd))}`,
      "does not hold UTF-8 text",
    ],
    [
      "a payload that is not JSON",
      `v1.${encodeBase64Url(new TextEncoder().encode("hello"))}`,
      "is not valid JSON",
    ],
  ])("refuses %s", (_name, link, message) => {
    expect(issuesOf(decodeThemeLink(link))).toEqual([{ path: "theme", message }]);
  });

  it("refuses a payload longer than the bound, before decoding it", () => {
    const link = `v1.${"A".repeat(THEME_LINK_MAX_LENGTH + 1)}`;

    expect(issuesOf(decodeThemeLink(link))).toEqual([
      {
        path: "theme",
        message: `is longer than ${String(THEME_LINK_MAX_LENGTH)} characters`,
      },
    ]);
  });

  it("names the failing fields of a link that holds a wrong theme", () => {
    const wrong = replaceAt(buildThemeInput(), ["checkers", "white", "fill"], "white");

    expect(issuesOf(decodeThemeLink(linkOf(wrong))).map((issue) => issue.path)).toEqual(
      ["checkers.white.fill"],
    );
  });

  it("never throws, whatever the text", () => {
    fc.assert(
      fc.property(fc.string(), (text) => {
        expect(() => decodeThemeLink(text)).not.toThrow();
        expect(() => decodeThemeLink(`v1.${text}`)).not.toThrow();
        expect(() => parseThemeImport(text)).not.toThrow();
      }),
    );
  });
});

describe("themeLinkFragment and themeFromHash", () => {
  it("puts the link in a fragment parameter called theme", () => {
    expect(themeLinkFragment(THEME)).toBe(`#theme=${encodeThemeLink(THEME)}`);
  });

  it.each(["#", ""])(
    "finds the theme in the fragment, written with %j first",
    (hash) => {
      const fragment = themeLinkFragment(THEME).replace("#", hash);

      expect(themeFromHash(fragment)).toEqual({ ok: true, theme: THEME });
    },
  );

  it("finds the theme among other parameters", () => {
    expect(themeFromHash(`#a=1&theme=${encodeThemeLink(THEME)}&b=2`)).toEqual({
      ok: true,
      theme: THEME,
    });
  });

  it.each(["", "#", "#top", "#other=v1.abc", "#themes=v1.abc"])(
    "is null when the fragment %j holds no theme",
    (hash) => {
      expect(themeFromHash(hash)).toBeNull();
    },
  );

  it("refuses a theme that is wrong, naming why", () => {
    expect(
      issuesOf(themeFromHash("#theme=v1.!!!") ?? { ok: true, theme: THEME }),
    ).toEqual([{ path: "theme", message: "is not base64url text" }]);
  });
});

describe("parseThemeImport", () => {
  const link = encodeThemeLink(THEME);

  it.each([
    ["JSON", formatThemeJson(THEME)],
    ["JSON with spaces around it", `\n  ${formatThemeJson(THEME)}  `],
    ["the link's text", link],
    ["the fragment", `#theme=${link}`],
    ["the parameter", `theme=${link}`],
    ["a whole address", `https://example.test/settings/theme#theme=${link}`],
    ["a link with spaces around it", `  ${link}\n`],
  ])("reads %s", (_name, text) => {
    expect(parseThemeImport(text)).toEqual({ ok: true, theme: THEME });
  });

  it.each(["", "   ", "hello world", "https://example.test/settings/theme"])(
    "says %j is neither a link nor JSON",
    (text) => {
      expect(issuesOf(parseThemeImport(text))).toEqual([
        { path: "theme", message: "is neither a theme link nor theme JSON" },
      ]);
    },
  );

  it("reports the faulty field of an imported theme", () => {
    const wrong = replaceAt(buildThemeInput(), ["cube", "face"], "none");

    expect(
      issuesOf(parseThemeImport(JSON.stringify(wrong))).map((i) => i.path),
    ).toEqual(["cube.face"]);
    expect(parseTheme(wrong).ok).toBe(false);
  });
});
