import { useId } from "react";

import {
  COLOR_VISIONS,
  type ColorVision,
  simulateTheme,
  type ThemeV1,
} from "../../domain/theme";
import { Board } from "../../shared/board";
import { ThemeProvider } from "../../shared/theme";
import { FOCUS } from "./styles";
import { PREVIEW_BOARD } from "./preview-board";
import { VISION_NAMES } from "./token-labels";

/** The preview's way of seeing: normal vision, or a simulation. */
export type PreviewVision = ColorVision | "normal";

/** Props of {@link PreviewPanel}. */
export interface PreviewPanelProps {
  /** The theme being edited. */
  readonly theme: ThemeV1;
  readonly vision: PreviewVision;
  readonly onVisionChange: (vision: PreviewVision) => void;
}

const VISIONS: readonly PreviewVision[] = Object.freeze(["normal", ...COLOR_VISIONS]);

function visionName(vision: PreviewVision): string {
  return vision === "normal" ? "Normal vision" : VISION_NAMES[vision];
}

function shownTheme(theme: ThemeV1, vision: PreviewVision): ThemeV1 {
  return vision === "normal" ? theme : simulateTheme(theme, vision);
}

/**
 * The live preview (BG-43): the board with checkers on the points, on the bar and borne
 * off, the dice and the cube, and a sample of the interface, drawn in the edited theme
 * inside a nested `ThemeProvider` while the editor itself keeps the player's theme
 * (ADR-008). "Preview as" re-draws it through a colour-blind simulation: the theme's own
 * colours are transformed, so the same board draws both. The picture is decorative and
 * inert (BG-43 Q005): its caption says what it shows.
 */
export function PreviewPanel({ theme, vision, onVisionChange }: PreviewPanelProps) {
  const headingId = useId();
  const groupName = useId();
  const captionId = useId();
  return (
    <section aria-labelledby={headingId} className="grid gap-2">
      <h2 id={headingId} className="text-xl font-bold">
        Preview
      </h2>
      <fieldset className="grid gap-1">
        <legend className="font-semibold">Preview as</legend>
        <div className="flex flex-wrap gap-x-4 gap-y-1">
          {VISIONS.map((option) => (
            <label key={option} className="flex items-center gap-1">
              <input
                type="radio"
                name={groupName}
                checked={vision === option}
                className={FOCUS}
                onChange={() => {
                  onVisionChange(option);
                }}
              />
              {visionName(option)}
            </label>
          ))}
        </div>
      </fieldset>
      <figure aria-labelledby={captionId} className="grid gap-2">
        <div inert>
          <ThemeProvider
            theme={shownTheme(theme, vision)}
            className="grid gap-3 rounded-2xl p-3"
          >
            <Board view={PREVIEW_BOARD} viewer="white" label="Preview board" />
            <div className="grid gap-1 rounded-xl border border-ui-border bg-ui-surface p-3">
              <p>Text on a panel</p>
              <p className="text-ui-text-muted">Muted text on a panel</p>
              <p className="flex flex-wrap items-center gap-2">
                <span className="rounded-md bg-ui-accent px-3 py-1 font-semibold text-ui-on-accent">
                  Accent
                </span>
                <span className="rounded-md px-3 py-1 outline-2 outline-offset-2 outline-ui-focus">
                  Focus ring
                </span>
              </p>
            </div>
          </ThemeProvider>
        </div>
        <figcaption
          id={captionId}
          className="rounded-lg bg-ui-surface px-3 py-2 text-sm"
        >
          The board and the interface in &ldquo;{theme.name}&rdquo;
          {vision === "normal" ? "" : `, as seen with ${vision}`}.
        </figcaption>
      </figure>
    </section>
  );
}
