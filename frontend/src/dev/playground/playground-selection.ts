import {
  type BoardFixture,
  type FixtureId,
  type HomeSide,
  isSide,
  type Side,
} from "../../domain/board";
import {
  getThemePreset,
  isThemePresetId,
  THEME_PRESETS,
  type ThemePreset,
  type ThemePresetId,
} from "../../domain/theme";
import { BOARD_FIXTURES } from "../../fixtures/board-fixtures";
import { GOLDEN_FIXTURES } from "../../fixtures/golden-fixtures";

/** The value of the `fixture` and `preset` parameters that selects every item. */
export const ALL = "all";

/** The URL query parameters the playground reads (spec M003). */
export const PLAYGROUND_PARAMETERS = Object.freeze({
  fixture: "fixture",
  preset: "preset",
  viewer: "viewer",
  homeSide: "home",
} as const);

/** A group's value of the `fixture` parameter, which selects the whole group. */
export type FixtureGroupKey = "drawing-cases" | "goldens";

/** A named group of fixtures, as the playground's fixture picker shows them. */
export interface FixtureGroup {
  /** The group's value in the URL, such as `goldens`. */
  readonly key: FixtureGroupKey;
  readonly label: string;
  readonly fixtures: readonly BoardFixture[];
}

/**
 * The fixtures the playground can show: the drawing cases of BG-14, then the engine's
 * golden positions of BG-8.
 */
export const PLAYGROUND_FIXTURE_GROUPS: readonly FixtureGroup[] = Object.freeze([
  Object.freeze({
    key: "drawing-cases",
    label: "Drawing cases",
    fixtures: BOARD_FIXTURES,
  }),
  Object.freeze({ key: "goldens", label: "Engine goldens", fixtures: GOLDEN_FIXTURES }),
]);

/** What the `fixture` parameter selects: one fixture, one group, or all of them. */
export type FixtureChoice = FixtureId | FixtureGroupKey | typeof ALL;

/** Every fixture of {@link PLAYGROUND_FIXTURE_GROUPS}, in order. */
export const PLAYGROUND_FIXTURES: readonly BoardFixture[] = Object.freeze(
  PLAYGROUND_FIXTURE_GROUPS.flatMap((group) => group.fixtures),
);

/** The sides of the board where the viewer's home can be, in the picker's order. */
export const HOME_SIDES: readonly HomeSide[] = Object.freeze([
  "right",
  "left",
] as const);

const DEFAULT_FIXTURE_ID = "opening";
const DEFAULT_VIEWER: Side = "white";
const DEFAULT_HOME_SIDE: HomeSide = "right";

/** What the playground shows, as its URL says (spec M001). */
export interface PlaygroundSelection {
  /** The fixture to show, a group of them, or `all` of them. */
  readonly fixture: FixtureChoice;
  /** The preset to show each board in, or `all` of them. */
  readonly preset: ThemePresetId | typeof ALL;
  /** Whose side every board shows at the bottom. */
  readonly viewer: Side;
  /** Where the viewer's home board is on every board. */
  readonly homeSide: HomeSide;
  /** One sentence per URL value that was not understood and fell back to its default. */
  readonly notices: readonly string[];
}

function fixtureById(id: string): BoardFixture | undefined {
  return PLAYGROUND_FIXTURES.find((fixture) => fixture.id === id);
}

function groupByKey(key: string): FixtureGroup | undefined {
  return PLAYGROUND_FIXTURE_GROUPS.find((group) => group.key === key);
}

function isHomeSide(value: string): value is HomeSide {
  return HOME_SIDES.some((homeSide) => homeSide === value);
}

/** The fixture shown when the URL names none; it must be in the catalogue. */
const DEFAULT_FIXTURE: BoardFixture = (() => {
  const fixture = fixtureById(DEFAULT_FIXTURE_ID);
  if (fixture === undefined) {
    throw new Error(
      `The playground's default fixture "${DEFAULT_FIXTURE_ID}" is missing.`,
    );
  }
  return fixture;
})();

/** One parameter's value, and the notice to show when the URL's value was unknown. */
interface Reading<T> {
  readonly value: T;
  readonly notice?: string;
}

function readFixture(value: string): Reading<FixtureChoice> {
  if (value === ALL) {
    return { value: ALL };
  }
  const group = groupByKey(value);
  if (group !== undefined) {
    return { value: group.key };
  }
  const fixture = fixtureById(value);
  return fixture === undefined
    ? {
        value: DEFAULT_FIXTURE.id,
        notice: `Unknown fixture "${value}": showing ${DEFAULT_FIXTURE.id}.`,
      }
    : { value: fixture.id };
}

function readPreset(value: string): Reading<ThemePresetId | typeof ALL> {
  if (value === ALL || isThemePresetId(value)) {
    return { value };
  }
  return { value: ALL, notice: `Unknown preset "${value}": showing all presets.` };
}

function readViewer(value: string): Reading<Side> {
  return isSide(value)
    ? { value }
    : {
        value: DEFAULT_VIEWER,
        notice: `Unknown viewer "${value}": showing White at the bottom.`,
      };
}

function readHomeSide(value: string): Reading<HomeSide> {
  return isHomeSide(value)
    ? { value }
    : {
        value: DEFAULT_HOME_SIDE,
        notice: `Unknown home side "${value}": showing the home side on the right.`,
      };
}

/** Reads one parameter with its reader; an absent or empty value takes the default. */
function readParameter<T>(
  query: URLSearchParams,
  name: string,
  read: (value: string) => Reading<T>,
  fallback: T,
): Reading<T> {
  const value = query.get(name);
  return value === null || value === "" ? { value: fallback } : read(value);
}

/**
 * Reads the playground's selection from a URL query (spec L001). A missing or empty value
 * takes its default; an unknown value takes its default too, and adds a notice that
 * quotes it. A repeated parameter counts with its first value. Never throws.
 *
 * @param search - The URL's query, with or without its leading `?`.
 * @returns The selection: one fixture, a group or `all` (default `opening`), one preset or
 *   `all` (default `all`), the viewer (default White) and the home side (default right).
 */
export function parsePlaygroundSelection(search: string): PlaygroundSelection {
  const query = new URLSearchParams(search);
  const fixture = readParameter(
    query,
    PLAYGROUND_PARAMETERS.fixture,
    readFixture,
    DEFAULT_FIXTURE.id,
  );
  const preset = readParameter(query, PLAYGROUND_PARAMETERS.preset, readPreset, ALL);
  const viewer = readParameter(
    query,
    PLAYGROUND_PARAMETERS.viewer,
    readViewer,
    DEFAULT_VIEWER,
  );
  const homeSide = readParameter(
    query,
    PLAYGROUND_PARAMETERS.homeSide,
    readHomeSide,
    DEFAULT_HOME_SIDE,
  );
  const notices = [fixture, preset, viewer, homeSide].flatMap((reading) =>
    reading.notice === undefined ? [] : [reading.notice],
  );
  return Object.freeze({
    fixture: fixture.value,
    preset: preset.value,
    viewer: viewer.value,
    homeSide: homeSide.value,
    notices: Object.freeze(notices),
  });
}

/**
 * Lists the fixtures a selection shows.
 *
 * @param selection - A selection from {@link parsePlaygroundSelection}.
 * @returns Every fixture of the catalogue for `all`, a group's fixtures for its key,
 *   otherwise the chosen one; always in catalogue order.
 */
export function selectedFixtures(
  selection: PlaygroundSelection,
): readonly BoardFixture[] {
  if (selection.fixture === ALL) {
    return PLAYGROUND_FIXTURES;
  }
  return (
    groupByKey(selection.fixture)?.fixtures ??
    PLAYGROUND_FIXTURES.filter((fixture) => fixture.id === selection.fixture)
  );
}

/**
 * Lists the presets a selection shows each fixture in.
 *
 * @param selection - A selection from {@link parsePlaygroundSelection}.
 * @returns The six presets in display order for `all`, otherwise the chosen one.
 */
export function selectedPresets(
  selection: PlaygroundSelection,
): readonly ThemePreset[] {
  return selection.preset === ALL ? THEME_PRESETS : [getThemePreset(selection.preset)];
}

/**
 * Names one board of the playground, so that boards side by side can be told apart and
 * found by role and name (BG-15 E011).
 *
 * @param fixture - The board's fixture.
 * @param preset - The preset the board wears.
 * @returns `<fixture id> in <preset name>`, such as `bear-off in Midnight`.
 */
export function boardLabel(fixture: BoardFixture, preset: ThemePreset): string {
  return `${fixture.id} in ${preset.theme.name}`;
}
