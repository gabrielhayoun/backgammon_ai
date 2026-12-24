import { useId, type ReactNode } from "react";

import { FeelControls, type Preferences } from "../../shared/preferences";
import { PresetPicker } from "./PresetPicker";

/** Props of {@link SettingsPage}. */
export interface SettingsPageProps {
  /** The page's preferences, which every control reads and changes. */
  readonly preferences: Preferences;
  /** What follows the picker, such as the link to the theme editor (the app routes). */
  readonly children?: ReactNode;
}

const PANEL =
  "mx-4 grid gap-3 rounded-2xl border border-ui-border bg-ui-surface px-6 py-4 sm:mx-0";

/**
 * The settings page (BG-42): the theme, the animation speed and the sound, kept in this
 * browser. A change applies at once, without a reload. The page knows no routes: the app
 * hands it the link to the theme editor.
 */
export function SettingsPage({ preferences, children }: SettingsPageProps) {
  const themeHeading = useId();
  const feelHeading = useId();
  return (
    <div className="grid gap-4">
      <header className={`${PANEL} gap-1`}>
        <h1 className="text-[length:clamp(1.75rem,5vw,2.75rem)] leading-tight font-bold">
          Settings
        </h1>
        <p className="text-ui-text-muted">
          Kept in this browser only: another browser, or a cleared site, starts from the
          defaults.
        </p>
      </header>
      <section aria-labelledby={themeHeading} className={PANEL}>
        <h2 id={themeHeading} className="text-xl font-bold">
          Theme
        </h2>
        <PresetPicker preferences={preferences} />
        {children}
      </section>
      <section aria-labelledby={feelHeading} className={PANEL}>
        <h2 id={feelHeading} className="text-xl font-bold">
          Game feel
        </h2>
        <FeelControls preferences={preferences} />
      </section>
    </div>
  );
}
