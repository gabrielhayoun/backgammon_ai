import { FeelControls, type Preferences } from "../../shared/preferences";

/** Props of {@link FeelSettings}. */
export interface FeelSettingsProps {
  readonly preferences: Preferences;
}

const FOCUS =
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus";

/**
 * The room's settings (BG-28): the animation speed and the sound effects behind a
 * disclosure, so a player can change them during a game. They are the same controls,
 * over the same preferences, as the settings page's (BG-42).
 */
export function FeelSettings({ preferences }: FeelSettingsProps) {
  return (
    <details className="mx-4 rounded-xl border border-ui-border bg-ui-surface px-4 py-2 sm:mx-0">
      <summary className={`cursor-pointer font-semibold ${FOCUS}`}>Settings</summary>
      <div className="mt-2">
        <FeelControls preferences={preferences} />
      </div>
    </details>
  );
}
