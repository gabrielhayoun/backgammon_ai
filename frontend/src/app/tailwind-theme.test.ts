import { describe, expect, it } from "vitest";

import { COLOR_TOKENS } from "../domain/theme";

// The stylesheet as text. eslint-plugin-boundaries cannot resolve a `?raw` import, so
// the file is loaded with Vite's glob import instead (app may read styles either way).
const themeCss = Object.values(
  import.meta.glob<string>("../styles/theme.css", {
    query: "?raw",
    import: "default",
    eager: true,
  }),
).join("");

function themeInlineBlock(css: string): string {
  const block = /@theme inline\s*\{([^}]*)\}/.exec(css)?.[1];
  if (block === undefined) {
    throw new Error("src/styles/theme.css has no @theme inline block.");
  }
  return block;
}

function declarations(block: string): readonly string[] {
  return block
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .split(";")
    .map((declaration) => declaration.trim())
    .filter((declaration) => declaration !== "");
}

describe("the Tailwind theme in src/styles/theme.css", () => {
  const block = themeInlineBlock(themeCss);

  it("removes Tailwind's default colours first, so only tokens compile", () => {
    expect(declarations(block)[0]).toBe("--color-*: initial");
  });

  it("maps every colour token, in catalogue order, to its theme variable", () => {
    expect(declarations(block).slice(1)).toEqual(
      COLOR_TOKENS.map(
        (token) => `--color-${token.tailwindColor}: var(${token.cssVariable})`,
      ),
    );
  });
});
