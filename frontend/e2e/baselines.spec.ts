import { existsSync, readdirSync } from "node:fs";
import { join, sep } from "node:path";

import { expect, test } from "@playwright/test";

import { BASELINE_FOLDER, expectedBaselines } from "./support/visual-matrix";

// The committed baselines are exactly the visual matrix (BG-17 I007, Q014): none missing,
// and none left behind by a renamed fixture or a removed case, since --update-snapshots
// writes files but never deletes them. It reads files only, so it runs everywhere.

function baselinesIn(folder: string): readonly string[] {
  if (!existsSync(folder)) {
    return [];
  }
  return readdirSync(folder, { recursive: true, encoding: "utf8" })
    .filter((path) => path.endsWith(".png"))
    .map((path) => path.split(sep).join("/"))
    .sort();
}

test("the profile's baselines are exactly the visual matrix's", () => {
  const { name, testDir } = test.info().project;
  const found = baselinesIn(join(testDir, BASELINE_FOLDER, name));
  const expected = expectedBaselines(name);

  expect({
    missing: expected.filter((path) => !found.includes(path)),
    unexpected: found.filter((path) => !expected.includes(path)),
  }).toEqual({ missing: [], unexpected: [] });
});
