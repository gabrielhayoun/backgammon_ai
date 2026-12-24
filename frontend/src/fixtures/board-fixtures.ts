import {
  type BoardFixture,
  formatFixtureIssue,
  parseBoardFixtures,
} from "../domain/board";
import standInFixtures from "./board-positions.json";

/**
 * The drawing cases, as decoded JSON: `board-positions.json` holds hand-written positions
 * in board fixture format v1 (BG-14), kept beside the engine's goldens for what the
 * goldens do not draw: every cube owner, both sides on the bar at once and a full tray
 * (BG-15 Q012). Tests and the dev playground render them; production code never imports
 * `src/fixtures` (BG-17 Q002). This loader is the only code in `src` that knows where the
 * file lives.
 */
export const RAW_BOARD_FIXTURES: unknown = standInFixtures;

function loadBoardFixtures(): readonly BoardFixture[] {
  const result = parseBoardFixtures(RAW_BOARD_FIXTURES);
  if (!result.ok) {
    throw new Error(`Invalid board fixtures: ${formatFixtureIssue(result.issue)}`);
  }
  return result.fixtures;
}

/** Every drawing case, parsed and in file order. Importing this fails loudly on a bad file. */
export const BOARD_FIXTURES: readonly BoardFixture[] = loadBoardFixtures();

/**
 * Looks a drawing case up by id.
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
