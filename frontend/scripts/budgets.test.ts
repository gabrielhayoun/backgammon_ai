import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { gzipSync } from "node:zlib";

import { describe, expect, it } from "vitest";

import { initialAssets, measure, overBudget, readBuild } from "./budgets";

// A build as Vite 8 writes it: the entry script, the libraries it preloads, a stylesheet,
// and chunks the router fetches on demand.
const INDEX_HTML = `<!doctype html>
<html lang="en">
  <head>
    <script type="module" crossorigin src="/assets/index-A1.js"></script>
    <link rel="modulepreload" crossorigin href="/assets/react-B2.js">
    <link rel="modulepreload" crossorigin href="/assets/vendor-C3.js">
    <link rel="stylesheet" crossorigin href="/assets/index-D4.css">
    <link rel="icon" type="image/svg+xml" href="/favicon.svg" />
  </head>
  <body><div id="root"></div></body>
</html>`;

const SIZES = {
  "assets/index-A1.js": 40_000,
  "assets/react-B2.js": 60_000,
  "assets/vendor-C3.js": 50_000,
  "assets/index-D4.css": 5_000,
  "assets/ReplayRoute-E5.js": 18_000,
  "assets/SettingsRoute-F6.js": 12_000,
  "assets/landing-match-G7.js": 3_000,
};

describe("initialAssets", () => {
  it("lists the module script and the preloaded modules, and the styles", () => {
    expect(initialAssets(INDEX_HTML)).toEqual({
      scripts: ["assets/index-A1.js", "assets/react-B2.js", "assets/vendor-C3.js"],
      styles: ["assets/index-D4.css"],
    });
  });

  it("ignores the icon and links without an address", () => {
    expect(
      initialAssets('<link rel="modulepreload"><link rel="icon" href="/x.svg">'),
    ).toEqual({
      scripts: [],
      styles: [],
    });
  });
});

describe("measure", () => {
  it("adds what the page loads at once, and finds the largest chunk it does not", () => {
    expect(measure(INDEX_HTML, SIZES)).toEqual({
      initialJs: 150_000,
      largestRouteChunk: 18_000,
      largestRouteChunkFile: "assets/ReplayRoute-E5.js",
      css: 5_000,
    });
  });

  it("counts every stylesheet of the build, the lazy ones too", () => {
    const sizes = { ...SIZES, "assets/ReplayRoute-H8.css": 2_000 };

    expect(measure(INDEX_HTML, sizes).css).toBe(7_000);
  });

  it("has no route chunk when the build has none", () => {
    const sizes = {
      "assets/index-A1.js": 1,
      "assets/react-B2.js": 1,
      "assets/vendor-C3.js": 1,
      "assets/index-D4.css": 1,
    };

    expect(measure(INDEX_HTML, sizes)).toMatchObject({
      largestRouteChunk: 0,
      largestRouteChunkFile: "",
    });
  });

  it("refuses a page that loads a file the build does not hold", () => {
    expect(() => measure(INDEX_HTML, { "assets/index-A1.js": 1 })).toThrow(
      /react-B2\.js, which the build does not hold/,
    );
  });
});

describe("overBudget", () => {
  const budgets = { initialJs: 160_000, largestRouteChunk: 20_000, css: 6_000 };

  it("passes a build within every limit, and at a limit exactly", () => {
    expect(overBudget(measure(INDEX_HTML, SIZES), budgets)).toEqual([]);
    expect(
      overBudget(measure(INDEX_HTML, SIZES), { ...budgets, initialJs: 150_000 }),
    ).toEqual([]);
  });

  it("names each limit that is passed, and by how much", () => {
    const heavy = {
      ...SIZES,
      "assets/index-A1.js": 60_000,
      "assets/ReplayRoute-E5.js": 25_000,
    };

    expect(overBudget(measure(INDEX_HTML, heavy), budgets)).toEqual([
      "initial JavaScript is 170000 bytes gzipped, 10000 over its budget of 160000",
      "largest route chunk (assets/ReplayRoute-E5.js) is 25000 bytes gzipped, 5000 over its budget of 20000",
    ]);
  });
});

describe("readBuild", () => {
  it("reads the gzipped size of the scripts and styles of a build folder", () => {
    const directory = mkdtempSync(join(tmpdir(), "bg-budget-"));
    mkdirSync(join(directory, "assets"));
    const script = "export const answer = 42;\n".repeat(200);
    writeFileSync(join(directory, "index.html"), INDEX_HTML);
    writeFileSync(join(directory, "assets", "index-A1.js"), script);
    writeFileSync(join(directory, "assets", "index-D4.css"), "a{color:red}");
    writeFileSync(join(directory, "assets", "logo.svg"), "<svg/>");

    const build = readBuild(directory);

    expect(build.indexHtml).toBe(INDEX_HTML);
    expect(Object.keys(build.sizes).sort()).toEqual([
      "assets/index-A1.js",
      "assets/index-D4.css",
    ]);
    expect(build.sizes["assets/index-A1.js"]).toBe(
      gzipSync(script, { level: 9 }).length,
    );
    expect(build.sizes["assets/index-A1.js"]).toBeLessThan(script.length / 10);
  });
});
