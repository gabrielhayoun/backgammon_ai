import {
  type BoardFixture,
  formatFixtureIssue,
  parseBoardFixtures,
} from "../../domain/board/board-fixtures";

// The golden file lives outside `src`, where eslint-plugin-boundaries refuses imports, so
// it is loaded with Vite's glob import, as the Tailwind mapping test loads its stylesheet.
const goldenFiles = import.meta.glob<unknown>(
  "../../../../contracts/fixtures/golden-positions.json",
  { eager: true, import: "default" },
);

/**
 * The engine's golden positions (BG-8) as decoded JSON: hand-checked positions, each with
 * the roll of the side to move, in board fixture format v1, shared with the backend's
 * tests through `contracts/fixtures/`. This loader is the only frontend code that knows
 * where the file lives; the stand-ins of `board-fixtures.ts` stay for the drawing cases
 * the goldens do not cover (cube owners, a full tray, both sides on the bar at once).
 */
export const RAW_GOLDEN_FIXTURES: unknown = Object.values(goldenFiles)[0];

function loadGoldenFixtures(): readonly BoardFixture[] {
  const result = parseBoardFixtures(RAW_GOLDEN_FIXTURES);
  if (!result.ok) {
    throw new Error(`Invalid golden positions: ${formatFixtureIssue(result.issue)}`);
  }
  return result.fixtures;
}

/** Every golden position, parsed and in file order. Importing this fails loudly on a bad file. */
export const GOLDEN_FIXTURES: readonly BoardFixture[] = loadGoldenFixtures();
