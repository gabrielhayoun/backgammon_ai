import {
  type BoardFixture,
  formatFixtureIssue,
  parseBoardFixtures,
} from "../../domain/board/board-fixtures";
import standInFixtures from "./board-positions.json";

/**
 * The board fixture file the tests render, as decoded JSON.
 *
 * Stand-in (BG-14): `board-positions.json` holds hand-written positions in board fixture
 * format v1, until BG-8 exports the GNU Backgammon golden positions to
 * `contracts/fixtures/`. To swap them in, import the golden file here instead, adapt
 * `parseBoardFixtures` only if its format differs, and delete `board-positions.json`.
 * This loader is the only code that knows where the fixtures live.
 */
export const RAW_BOARD_FIXTURES: unknown = standInFixtures;

function loadBoardFixtures(): readonly BoardFixture[] {
  const result = parseBoardFixtures(RAW_BOARD_FIXTURES);
  if (!result.ok) {
    throw new Error(`Invalid board fixtures: ${formatFixtureIssue(result.issue)}`);
  }
  return result.fixtures;
}

/** Every board fixture, parsed and in file order. Importing this fails loudly on a bad file. */
export const BOARD_FIXTURES: readonly BoardFixture[] = loadBoardFixtures();

/**
 * Looks a board fixture up by id.
 *
 * @param id - The fixture's id, such as `opening`.
 * @returns The parsed fixture.
 * @throws Error when no fixture has that id.
 */
export function boardFixture(id: string): BoardFixture {
  const fixture = BOARD_FIXTURES.find((candidate) => candidate.id === id);
  if (fixture === undefined) {
    throw new Error(`No board fixture has the id "${id}".`);
  }
  return fixture;
}
