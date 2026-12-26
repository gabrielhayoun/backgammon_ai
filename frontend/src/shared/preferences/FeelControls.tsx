import { useId } from "react";

import { ANIMATION_SPEEDS, type AnimationSpeed, type Preferences } from "./preferences";
import { usePrefersReducedMotion } from "./reduced-motion";
import { usePreferences } from "./use-preferences";

/** Props of {@link FeelControls}. */
export interface FeelControlsProps {
  readonly preferences: Preferences;
}

const SPEED_NAMES: Readonly<Record<AnimationSpeed, string>> = Object.freeze({
  slow: "Slow",
  normal: "Normal",
  fast: "Fast",
});

const FOCUS =
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus";

/**
 * The controls of how the game feels (BG-28, BG-42): the animation speed, the sound
 * effects and (BG-69) whether the bots' commentary is announced to screen readers, a
 * native radio group and two checkboxes. The settings page and the game room's
 * own settings both show them, over the same preferences. When the system asks for
 * reduced motion, the board moves at once whatever the speed, and the controls say so.
 */
export function FeelControls({ preferences }: FeelControlsProps) {
  const name = useId();
  const speed = usePreferences(preferences, (state) => state.speed);
  const sound = usePreferences(preferences, (state) => state.sound);
  const announce = usePreferences(preferences, (state) => state.announceCommentary);
  const reducedMotion = usePrefersReducedMotion();
  return (
    <div className="grid gap-3">
      <fieldset className="grid gap-1">
        <legend className="font-semibold">Animation speed</legend>
        <div className="flex flex-wrap gap-4">
          {ANIMATION_SPEEDS.map((option) => (
            <label key={option} className="flex items-center gap-1">
              <input
                type="radio"
                name={name}
                value={option}
                checked={speed === option}
                className={FOCUS}
                onChange={() => {
                  preferences.setSpeed(option);
                }}
              />
              {SPEED_NAMES[option]}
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
          checked={sound}
          className={FOCUS}
          onChange={(event) => {
            preferences.setSound(event.target.checked);
          }}
        />
        Sound effects
      </label>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={announce}
          className={FOCUS}
          onChange={(event) => {
            preferences.setAnnounceCommentary(event.target.checked);
          }}
        />
        Announce new commentary to screen readers
      </label>
    </div>
  );
}
