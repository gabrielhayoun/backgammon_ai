import {
  getThemePreset,
  THEME_PRESETS,
  type ThemePresetId,
} from "../../src/domain/theme";
import { DRAWING_CASE_IDS, GOLDEN_IDS } from "./fixtures";

/**
 * The folder, in `e2e/`, that holds the baselines: one subfolder per profile, then one
 * per preset (BG-17 M004).
 */
export const BASELINE_FOLDER = "__screenshots__";

/** One board to compare with its baseline: a fixture, a preset and an orientation. */
export interface VisualCase {
  readonly fixtureId: string;
  readonly presetId: ThemePresetId;
  /** The preset's display name, which the board's name uses. */
  readonly presetName: string;
  readonly viewer: "white" | "black";
  readonly homeSide: "right" | "left";
}

/** The profile that also takes the goldens and the mirrored cases (BG-17 Q008). */
export const FIXTURE_CASES_PROJECT = "chromium";

function visualCase(
  fixtureId: string,
  presetId: ThemePresetId,
  orientation: Pick<VisualCase, "viewer" | "homeSide"> = {
    viewer: "white",
    homeSide: "right",
  },
): VisualCase {
  const presetName = getThemePreset(presetId).theme.name;
  return Object.freeze({ fixtureId, presetId, presetName, ...orientation });
}

/**
 * The drawing cases in every preset, on every profile: where the presets' colours meet
 * every part of the drawing (BG-17 L002).
 */
export const PRESET_CASES: readonly VisualCase[] = Object.freeze(
  DRAWING_CASE_IDS.flatMap((fixtureId) =>
    THEME_PRESETS.map((preset) => visualCase(fixtureId, preset.id)),
  ),
);

/**
 * On {@link FIXTURE_CASES_PROJECT} only: every golden in Classic Tournament, and the
 * drawing cases from Black's side with the home on the left, in Colour-blind Safe.
 */
export const FIXTURE_CASES: readonly VisualCase[] = Object.freeze([
  ...GOLDEN_IDS.map((fixtureId) => visualCase(fixtureId, "classic-tournament")),
  ...DRAWING_CASE_IDS.map((fixtureId) =>
    visualCase(fixtureId, "colour-blind-safe", { viewer: "black", homeSide: "left" }),
  ),
]);

/**
 * The theme editor's baselines, on {@link FIXTURE_CASES_PROJECT} only (BG-43 Q008): the
 * preview's box in a theme edited by hand, and through deuteranopia. Paths are relative
 * to a profile's folder.
 */
export const EDITOR_BASELINES = Object.freeze({
  edited: "theme-editor/preview-edited.png",
  deuteranopia: "theme-editor/preview-deuteranopia.png",
});

/**
 * Says whether a case shows the board in another orientation than the default (White at
 * the bottom, home on the right).
 *
 * @param visualCase - A case of the matrix.
 * @returns `true` for Black at the bottom or the home on the left.
 */
export function isMirrored(visualCase: VisualCase): boolean {
  return visualCase.viewer !== "white" || visualCase.homeSide !== "right";
}

/**
 * Gives a case's baseline, as `toHaveScreenshot` takes it: the preset's folder, then the
 * fixture, with the orientation when it is not the default.
 *
 * @param visualCase - A case of the matrix.
 * @returns For example `["midnight", "bear-off.png"]` or
 *   `["colour-blind-safe", "opening--black-left.png"]`.
 */
export function baselineSegments(visualCase: VisualCase): readonly [string, string] {
  const orientation = isMirrored(visualCase)
    ? `--${visualCase.viewer}-${visualCase.homeSide}`
    : "";
  return [visualCase.presetId, `${visualCase.fixtureId}${orientation}.png`];
}

/**
 * Lists the baselines a profile must have, as paths relative to its folder.
 *
 * @param projectName - The Playwright project, such as `firefox`.
 * @returns The sorted paths, such as `midnight/bear-off.png`; on
 *   {@link FIXTURE_CASES_PROJECT}, the editor's two as well.
 */
export function expectedBaselines(projectName: string): readonly string[] {
  const cases =
    projectName === FIXTURE_CASES_PROJECT
      ? [...PRESET_CASES, ...FIXTURE_CASES]
      : PRESET_CASES;
  const editor =
    projectName === FIXTURE_CASES_PROJECT ? Object.values(EDITOR_BASELINES) : [];
  return [...cases.map((each) => baselineSegments(each).join("/")), ...editor].sort();
}
