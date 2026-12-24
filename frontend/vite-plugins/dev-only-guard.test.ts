import { describe, expect, it } from "vitest";

import { type BundleOutput, findDevOnlyOutput } from "./dev-only-guard";

const ROOTS = ["/repo/frontend/src/dev/", "/repo/frontend/src/fixtures/"];

function chunk(fileName: string, moduleIds: readonly string[]): BundleOutput {
  return { type: "chunk", fileName, moduleIds };
}

function asset(fileName: string): BundleOutput {
  return { type: "asset", fileName };
}

const CLEAN_BUNDLE: readonly BundleOutput[] = [
  asset("index.html"),
  asset("assets/index-a1b2c3.css"),
  asset("assets/felt-d4e5f6.svg"),
  chunk("assets/index-a1b2c3.js", [
    "/repo/frontend/src/main.tsx",
    "/repo/frontend/src/app/App.tsx",
    "/repo/frontend/src/shared/board/Board.tsx",
    "/repo/frontend/node_modules/react-dom/cjs/react-dom-client.production.js",
    "\0vite/modulepreload-polyfill.js",
  ]),
];

describe("findDevOnlyOutput", () => {
  it("passes a production bundle made of the app's own code", () => {
    expect(findDevOnlyOutput(CLEAN_BUNDLE, ROOTS)).toEqual([]);
  });

  it.each([
    ["a dev page", "/repo/frontend/src/dev/playground/Playground.tsx"],
    ["a fixture file", "/repo/frontend/src/fixtures/board-positions.json"],
    ["a module with a query", "/repo/frontend/src/dev/playground/main.tsx?import"],
    [
      "a virtual module",
      "\0/repo/frontend/src/fixtures/golden-fixtures.ts?commonjs-proxy",
    ],
  ])("reports %s in a chunk, with the chunk and the module", (_case, moduleId) => {
    const outputs = [...CLEAN_BUNDLE, chunk("assets/leak-0a1b2c.js", [moduleId])];

    expect(findDevOnlyOutput(outputs, ROOTS)).toEqual([
      `assets/leak-0a1b2c.js holds ${moduleId}`,
    ]);
  });

  it("reports an HTML page other than index.html", () => {
    const outputs = [...CLEAN_BUNDLE, asset("dev/playground.html")];

    expect(findDevOnlyOutput(outputs, ROOTS)).toEqual([
      "dev/playground.html is an HTML page other than index.html",
    ]);
  });

  it("passes modules whose paths only resemble a dev-only folder", () => {
    const outputs = [
      chunk("assets/index-a1b2c3.js", [
        "/repo/frontend/src/devtools/panel.ts",
        "/repo/frontend/src/shared/dev/label.ts",
        "/repo/frontend/src/fixtures-catalogue.ts",
      ]),
    ];

    expect(findDevOnlyOutput(outputs, ROOTS)).toEqual([]);
  });

  it("reports every problem at once, in bundle order", () => {
    const outputs = [
      chunk("assets/a.js", [
        "/repo/frontend/src/app/App.tsx",
        "/repo/frontend/src/dev/playground/Playground.tsx",
        "/repo/frontend/src/fixtures/board-fixtures.ts",
      ]),
      asset("dev/playground.html"),
    ];

    expect(findDevOnlyOutput(outputs, ROOTS)).toEqual([
      "assets/a.js holds /repo/frontend/src/dev/playground/Playground.tsx",
      "assets/a.js holds /repo/frontend/src/fixtures/board-fixtures.ts",
      "dev/playground.html is an HTML page other than index.html",
    ]);
  });
});
