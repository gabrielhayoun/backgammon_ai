import { useId } from "react";

import {
  ANIMATION_SPEEDS,
  type AnimationSpeed,
  type FeelPreferences,
  useFeel,
  usePrefersReducedMotion,
} from "../../shared/preferences";

/** Props of {@link FeelSettings}. */
export interface FeelSettingsProps {
  readonly preferences: FeelPreferences;
}

const SPEED_NAMES: Readonly<Record<AnimationSpeed, string>> = Object.freeze({
  slow: "Slow",
  normal: "Normal",
  fast: "Fast",
});

const FOCUS =
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus";

/**
 * The room's settings (BG-28): the animation speed and the sound effects, native radios
 * and a checkbox behind a disclosure. They are kept on this device until preferences
 * sync with the server in M3. When the system asks for reduced motion, the board moves
 * at once whatever the speed, and the settings say so.
 */
export function FeelSettings({ preferences }: FeelSettingsProps) {
  const name = useId();
  const feel = useFeel(preferences);
  const reducedMotion = usePrefersReducedMotion();
  return (
    <details className="mx-4 rounded-xl border border-ui-border bg-ui-surface px-4 py-2 sm:mx-0">
      <summary className={`cursor-pointer font-semibold ${FOCUS}`}>Settings</summary>
      <div className="mt-2 grid gap-3">
        <fieldset className="grid gap-1">
          <legend className="font-semibold">Animation speed</legend>
          <div className="flex flex-wrap gap-4">
            {ANIMATION_SPEEDS.map((speed) => (
              <label key={speed} className="flex items-center gap-1">
                <input
                  type="radio"
                  name={name}
                  value={speed}
                  checked={feel.speed === speed}
                  className={FOCUS}
                  onChange={() => {
                    preferences.setSpeed(speed);
                  }}
                />
                {SPEED_NAMES[speed]}
              </label>
            ))}
          </div>
          {reducedMotion ? (
            <p className="text-sm text-ui-text-muted">
              Your system asks for reduced motion: the board moves at once.
            </p>
          ) : null}
        </fieldset>
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={feel.sound}
            className={FOCUS}
            onChange={(event) => {
              preferences.setSound(event.target.checked);
            }}
          />
          Sound effects
        </label>
      </div>
    </details>
  );
}
