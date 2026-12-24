import { readFileSync } from "node:fs";

import {
  type BoardFixture,
  formatFixtureIssue,
  parseBoardFixtures,
} from "../../src/domain/board";

// The two files the app's loaders read (src/fixtures/). Specs are collected in Node,
// where Vite's glob import does not exist, so they read the files themselves and parse
// them with the same domain parser (BG-17 Q015). Move a file, and update both readers.
const DRAWING_CASES_FILE = new URL(
  "../../src/fixtures/board-positions.json",
  import.meta.url,
);
const GOLDENS_FILE = new URL(
  "../../../contracts/fixtures/golden-positions.json",
  import.meta.url,
);

function readFixtures(file: URL): readonly BoardFixture[] {
  const raw: unknown = JSON.parse(readFileSync(file, "utf8"));
  const result = parseBoardFixtures(raw);
  if (!result.ok) {
    throw new Error(
      `Invalid board fixtures in ${file.pathname}: ${formatFixtureIssue(result.issue)}`,
    );
  }
  return result.fixtures;
}

/** The ids of the drawing cases (BG-14), in file order: what the presets are shot on. */
export const DRAWING_CASE_IDS: readonly string[] = readFixtures(DRAWING_CASES_FILE).map(
  (fixture) => fixture.id,
);

/** The ids of the engine's golden positions (BG-8), in file order. */
export const GOLDEN_IDS: readonly string[] = readFixtures(GOLDENS_FILE).map(
  (fixture) => fixture.id,
);

/** Every fixture id, in the playground's catalogue order: drawing cases, then goldens. */
export const FIXTURE_IDS: readonly string[] = [...DRAWING_CASE_IDS, ...GOLDEN_IDS];
