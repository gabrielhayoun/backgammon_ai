import { useId } from "react";

import { SIDES } from "../../domain/board";
import { THEME_PRESETS } from "../../domain/theme";
import {
  ALL,
  HOME_SIDES,
  PLAYGROUND_FIXTURE_GROUPS,
  PLAYGROUND_PARAMETERS,
  type PlaygroundSelection,
} from "./playground-selection";

/** Props of {@link PlaygroundForm}. */
export interface PlaygroundFormProps {
  /** The selection the controls start on. */
  readonly selection: PlaygroundSelection;
  /** Classes for the form's panel, such as its surface and margins. */
  readonly className?: string;
}

// Controls are outlined in the accent colour, which every preset keeps 3:1 from surfaces.
// They shrink with their column: the longest fixture id would widen a phone's page.
const SELECT = [
  "w-full min-w-0 rounded-md border border-ui-accent bg-ui-surface px-2 py-1.5",
  "text-ui-text focus-visible:outline-2 focus-visible:outline-offset-2",
  "focus-visible:outline-ui-focus",
].join(" ");

const LAYOUT =
  "grid grid-cols-1 gap-3 px-6 sm:grid-cols-[repeat(4,minmax(0,1fr))_auto] sm:items-end";

const VIEWER_NAMES = Object.freeze({ white: "White", black: "Black" });
const HOME_SIDE_NAMES = Object.freeze({ right: "Right", left: "Left" });

/**
 * The playground's controls (BG-17): a native GET form whose four labelled selects
 * (fixture, preset, viewer, home side) start on the current selection. Pressing **Show**
 * loads the playground's URL with the chosen values, so the URL stays the only state;
 * nothing happens on change alone (WCAG 3.2.2).
 */
export function PlaygroundForm({ selection, className }: PlaygroundFormProps) {
  const ids = { fixture: useId(), preset: useId(), viewer: useId(), home: useId() };
  return (
    <form
      method="get"
      aria-label="Boards to show"
      className={className === undefined ? LAYOUT : `${className} ${LAYOUT}`}
    >
      <div className="grid gap-1">
        <label htmlFor={ids.fixture} className="font-semibold">
          Fixture
        </label>
        <select
          id={ids.fixture}
          name={PLAYGROUND_PARAMETERS.fixture}
          defaultValue={selection.fixture}
          className={SELECT}
        >
          <option value={ALL}>All fixtures</option>
          {PLAYGROUND_FIXTURE_GROUPS.map((group) => (
            <option key={group.key} value={group.key}>
              {`All ${group.label.toLowerCase()}`}
            </option>
          ))}
          {PLAYGROUND_FIXTURE_GROUPS.map((group) => (
            <optgroup key={group.key} label={group.label}>
              {group.fixtures.map((fixture) => (
                <option key={fixture.id} value={fixture.id}>
                  {fixture.id}
                </option>
              ))}
            </optgroup>
          ))}
        </select>
      </div>
      <div className="grid gap-1">
        <label htmlFor={ids.preset} className="font-semibold">
          Preset
        </label>
        <select
          id={ids.preset}
          name={PLAYGROUND_PARAMETERS.preset}
          defaultValue={selection.preset}
          className={SELECT}
        >
          <option value={ALL}>All presets</option>
          {THEME_PRESETS.map((preset) => (
            <option key={preset.id} value={preset.id}>
              {preset.theme.name}
            </option>
          ))}
        </select>
      </div>
      <div className="grid gap-1">
        <label htmlFor={ids.viewer} className="font-semibold">
          Viewer
        </label>
        <select
          id={ids.viewer}
          name={PLAYGROUND_PARAMETERS.viewer}
          defaultValue={selection.viewer}
          className={SELECT}
        >
          {SIDES.map((side) => (
            <option key={side} value={side}>
              {VIEWER_NAMES[side]}
            </option>
          ))}
        </select>
      </div>
      <div className="grid gap-1">
        <label htmlFor={ids.home} className="font-semibold">
          Home side
        </label>
        <select
          id={ids.home}
          name={PLAYGROUND_PARAMETERS.homeSide}
          defaultValue={selection.homeSide}
          className={SELECT}
        >
          {HOME_SIDES.map((homeSide) => (
            <option key={homeSide} value={homeSide}>
              {HOME_SIDE_NAMES[homeSide]}
            </option>
          ))}
        </select>
      </div>
      <button
        type="submit"
        className="rounded-md bg-ui-accent px-5 py-1.5 font-semibold text-ui-on-accent focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus"
      >
        Show
      </button>
    </form>
  );
}
