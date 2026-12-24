import {
  type BoardPosition,
  createBoardPosition,
  findPositionIssue,
} from "./board-position";
import { describeValue } from "./describe-value";
import {
  CENTERED_CUBE,
  type CubeState,
  type DiceState,
  type DieValue,
  isCubeOwner,
  isCubeValue,
  isDieValue,
  NO_DICE,
} from "./dice-and-cube";
import { isSide } from "./side";

/** The `format` every board fixture file declares. */
export const BOARD_FIXTURE_FORMAT = "backgammon-board-fixtures";

/** The version of the board fixture format this parser reads. */
export const BOARD_FIXTURE_VERSION = 1;

declare const fixtureIdBrand: unique symbol;

/** A board fixture's id: kebab-case, unique within its file, safe in a URL. */
export type FixtureId = string & { readonly [fixtureIdBrand]: true };

const FIXTURE_ID_PATTERN = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;

/**
 * Tells whether a value is a fixture id: a kebab-case string such as `bear-off`.
 *
 * @param value - Any value.
 * @returns `true` when `value` is a {@link FixtureId}.
 */
export function isFixtureId(value: unknown): value is FixtureId {
  return typeof value === "string" && FIXTURE_ID_PATTERN.test(value);
}

/** A named board to render: the position, the dice and the cube. */
export interface BoardFixture {
  readonly id: FixtureId;
  /** What the fixture shows, in one sentence. */
  readonly description: string;
  readonly position: BoardPosition;
  readonly dice: DiceState;
  readonly cube: CubeState;
}

/** The first problem found in a fixture file: the faulty field and what was expected. */
export interface FixtureIssue {
  /** The faulty field, such as `fixtures[2].checkers.white[7]`. */
  readonly path: string;
  /** What was expected there, and what was found. */
  readonly message: string;
}

/** The outcome of {@link parseBoardFixtures}: the fixtures, or the first issue. */
export type FixtureParseResult =
  | { readonly ok: true; readonly fixtures: readonly BoardFixture[] }
  | { readonly ok: false; readonly issue: FixtureIssue };

/**
 * Formats an issue as one line, `<path>: <message>`.
 *
 * @param issue - An issue returned by {@link parseBoardFixtures}.
 * @returns The line to show in an error or a log.
 */
export function formatFixtureIssue(issue: FixtureIssue): string {
  return `${issue.path}: ${issue.message}`;
}

/** Carries an issue from a nested reader up to {@link parseBoardFixtures}. */
class FixtureSchemaError extends Error {
  readonly issue: FixtureIssue;

  constructor(issue: FixtureIssue) {
    super(formatFixtureIssue(issue));
    this.name = "FixtureSchemaError";
    this.issue = issue;
  }
}

type JsonObject = Readonly<Record<string, unknown>>;

const ROOT_PATH = "fixture file";

function fail(path: string, message: string): never {
  throw new FixtureSchemaError({ path, message });
}

function fieldPath(path: string, key: string): string {
  return `${path}.${key}`;
}

function itemPath(path: string, index: number): string {
  return `${path}[${String(index)}]`;
}

function isJsonObject(value: unknown): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isList(value: unknown): value is readonly unknown[] {
  return Array.isArray(value);
}

function readObject(value: unknown, path: string): JsonObject {
  if (!isJsonObject(value)) {
    fail(path, `expected an object, got ${describeValue(value)}`);
  }
  return value;
}

function readPosition(value: unknown, path: string): BoardPosition {
  const checkers = readObject(value, path);
  const readCounts = (side: "white" | "black"): readonly unknown[] => {
    const counts = checkers[side];
    if (!isList(counts)) {
      fail(
        fieldPath(path, side),
        `expected an array of checker counts, got ${describeValue(counts)}`,
      );
    }
    return counts;
  };
  const input = { white: readCounts("white"), black: readCounts("black") };
  const issue = findPositionIssue(input);
  if (issue !== undefined) {
    fail(fieldPath(path, issue.path), issue.message);
  }
  return createBoardPosition(input);
}

function readDieValue(value: unknown, path: string): DieValue {
  if (!isDieValue(value)) {
    fail(path, `expected a die value from 1 to 6, got ${describeValue(value)}`);
  }
  return value;
}

function readDice(value: unknown, path: string): DiceState {
  if (value === undefined) {
    return NO_DICE;
  }
  const dice = readObject(value, path);
  const roller = dice.roller;
  if (!isSide(roller)) {
    fail(
      fieldPath(path, "roller"),
      `expected "white" or "black", got ${describeValue(roller)}`,
    );
  }
  const valuesPath = fieldPath(path, "values");
  const values = dice.values;
  if (!isList(values)) {
    fail(valuesPath, `expected a pair of die values, got ${describeValue(values)}`);
  }
  if (values.length !== 2) {
    fail(valuesPath, `expected 2 die values, got ${String(values.length)}`);
  }
  const [first, second] = values;
  const pair = Object.freeze([
    readDieValue(first, itemPath(valuesPath, 0)),
    readDieValue(second, itemPath(valuesPath, 1)),
  ] as const);
  return Object.freeze({ kind: "rolled", roller, values: pair });
}

function readCube(value: unknown, path: string): CubeState {
  if (value === undefined) {
    return CENTERED_CUBE;
  }
  const cube = readObject(value, path);
  const cubeValue = cube.value;
  if (!isCubeValue(cubeValue)) {
    fail(
      fieldPath(path, "value"),
      `expected a power of two (1, 2, 4 and so on), got ${describeValue(cubeValue)}`,
    );
  }
  const owner = cube.owner;
  if (!isCubeOwner(owner)) {
    fail(
      fieldPath(path, "owner"),
      `expected "center", "white" or "black", got ${describeValue(owner)}`,
    );
  }
  return Object.freeze({ value: cubeValue, owner });
}

function readFixture(value: unknown, path: string): BoardFixture {
  const fixture = readObject(value, path);
  const id = fixture.id;
  if (!isFixtureId(id)) {
    fail(
      fieldPath(path, "id"),
      `expected a kebab-case id such as "bear-off", got ${describeValue(id)}`,
    );
  }
  const description = fixture.description;
  if (typeof description !== "string" || description.trim() === "") {
    fail(
      fieldPath(path, "description"),
      `expected a non-empty description, got ${describeValue(description)}`,
    );
  }
  return Object.freeze({
    id,
    description,
    position: readPosition(fixture.checkers, fieldPath(path, "checkers")),
    dice: readDice(fixture.dice, fieldPath(path, "dice")),
    cube: readCube(fixture.cube, fieldPath(path, "cube")),
  });
}

function checkUniqueIds(fixtures: readonly BoardFixture[]): void {
  const firstIndexById = new Map<FixtureId, number>();
  fixtures.forEach((fixture, index) => {
    const firstIndex = firstIndexById.get(fixture.id);
    if (firstIndex !== undefined) {
      fail(
        fieldPath(itemPath("fixtures", index), "id"),
        `duplicate id "${fixture.id}", already used by ${itemPath("fixtures", firstIndex)}`,
      );
    }
    firstIndexById.set(fixture.id, index);
  });
}

function readFixtureFile(raw: unknown): readonly BoardFixture[] {
  const file = readObject(raw, ROOT_PATH);
  if (file.format !== BOARD_FIXTURE_FORMAT) {
    fail(
      "format",
      `expected "${BOARD_FIXTURE_FORMAT}", got ${describeValue(file.format)}`,
    );
  }
  if (file.version !== BOARD_FIXTURE_VERSION) {
    fail(
      "version",
      `expected ${String(BOARD_FIXTURE_VERSION)}, got ${describeValue(file.version)}`,
    );
  }
  const entries = file.fixtures;
  if (!isList(entries)) {
    fail("fixtures", `expected an array of fixtures, got ${describeValue(entries)}`);
  }
  if (entries.length === 0) {
    fail("fixtures", "expected at least one fixture");
  }
  const fixtures = entries.map((entry, index) =>
    readFixture(entry, itemPath("fixtures", index)),
  );
  checkUniqueIds(fixtures);
  return Object.freeze(fixtures);
}

/**
 * Parses a board fixture file (format version 1) at the boundary: checks its shape and
 * turns it into frozen, branded domain values. Fields the format does not define, such
 * as a golden's expected plays or Position ID, are ignored.
 *
 * @param raw - The decoded JSON of a fixture file.
 * @returns `{ ok: true, fixtures }` in file order, or `{ ok: false, issue }` naming the
 *   first faulty field. Errors that are not about the data are rethrown.
 */
export function parseBoardFixtures(raw: unknown): FixtureParseResult {
  try {
    return { ok: true, fixtures: readFixtureFile(raw) };
  } catch (error) {
    if (error instanceof FixtureSchemaError) {
      return { ok: false, issue: error.issue };
    }
    throw error;
  }
}
