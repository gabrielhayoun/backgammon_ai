import { useId } from "react";

import {
  canMoveThrough,
  type FrameMarks,
  frameOfIndex,
  type ReplayCommand,
} from "../../domain/replay";
import { OUTLINED_BUTTON } from "../../shared/match-ui";
import { CONTROLS, SHORTCUTS } from "./replay-keys";

/** Props of {@link ReplayControls}. */
export interface ReplayControlsProps {
  /** The marks of every frame, for the buttons that have nowhere to go. */
  readonly marks: readonly FrameMarks[];
  /** The index of the frame shown. */
  readonly index: number;
  readonly onCommand: (command: ReplayCommand) => void;
  /** The scrubber moved to the frame with this `seq`. */
  readonly onSeek: (frame: number) => void;
}

/**
 * The replay's controls (BG-45): a scrubber over every event, and the buttons that step
 * one event, turn or game either way and jump to the ends. The scrubber is a native range
 * input (spec Q001), named by its label and worded by its value text. A button that would
 * not move says so with `aria-disabled` and keeps the focus, so a keyboard user who
 * reaches an end does not lose their place (R001); each names its key.
 */
export function ReplayControls({
  marks,
  index,
  onCommand,
  onSeek,
}: ReplayControlsProps) {
  const sliderId = useId();
  const count = marks.length;
  const frame = frameOfIndex(index);
  const position = `${String(frame)} of ${String(count)}`;
  return (
    <div className="grid gap-3">
      <div className="flex items-center gap-3">
        <label htmlFor={sliderId} className="font-semibold">
          Event
        </label>
        <input
          id={sliderId}
          type="range"
          min={1}
          max={count}
          step={1}
          value={frame}
          aria-valuetext={position}
          onChange={(event) => {
            onSeek(Number(event.currentTarget.value));
          }}
          className="min-w-0 flex-1 accent-ui-accent focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus"
        />
        <output htmlFor={sliderId} className="tabular-nums">
          {position}
        </output>
      </div>
      <div
        role="group"
        aria-label="Step through the match"
        className="flex flex-wrap gap-2"
      >
        {CONTROLS.map((control) => {
          const enabled = canMoveThrough(marks, index, control.command);
          return (
            <button
              key={control.label}
              type="button"
              aria-keyshortcuts={control.shortcut}
              aria-disabled={!enabled}
              className={`${OUTLINED_BUTTON} aria-disabled:opacity-60`}
              onClick={() => {
                if (enabled) {
                  onCommand(control.command);
                }
              }}
            >
              {control.label}
            </button>
          );
        })}
      </div>
      <details className="text-sm">
        <summary className="cursor-pointer font-semibold">Keyboard shortcuts</summary>
        <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
          {SHORTCUTS.map((shortcut) => (
            <div key={shortcut.keys} className="contents">
              <dt>
                <kbd className="font-mono">{shortcut.keys}</kbd>
              </dt>
              <dd>{shortcut.does}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-2 text-ui-text-muted">
          They work while the focus is on these controls or on the list of events. On
          the board, the arrow keys move between the points.
        </p>
      </details>
    </div>
  );
}
