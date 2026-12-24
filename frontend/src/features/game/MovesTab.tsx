import { useId } from "react";

import type { AppliedEvent } from "../../shared/game-session";
import { describeEvent } from "../../shared/match-ui";
import { PANEL } from "../../shared/match-ui";

/** Props of {@link MovesTab}. */
export interface MovesTabProps {
  /** The events applied since the page loaded or last resynchronised, oldest first. */
  readonly log: readonly AppliedEvent[];
}

/**
 * The room's tabs (BG-27): one tab today, the match's moves, newest last; chat and
 * commentary join it in M4 and M5. With a single tab there is nothing to switch, so the
 * tab list needs no arrow keys yet.
 */
export function MovesTab({ log }: MovesTabProps) {
  const id = useId();
  const tabId = `${id}-moves-tab`;
  const panelId = `${id}-moves-panel`;
  return (
    <section className={PANEL}>
      <div role="tablist" aria-label="Match details" className="flex gap-2">
        <button
          id={tabId}
          type="button"
          role="tab"
          aria-selected="true"
          aria-controls={panelId}
          className="border-b-2 border-ui-accent px-1 font-semibold"
        >
          Moves
        </button>
      </div>
      <div
        id={panelId}
        role="tabpanel"
        aria-labelledby={tabId}
        // A panel without controls takes the focus, so the keyboard can scroll it (the
        // WAI-ARIA tabs pattern; axe's scrollable-region-focusable).
        // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
        tabIndex={0}
        className="max-h-64 overflow-y-auto rounded-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus"
      >
        {log.length === 0 ? (
          <p className="text-ui-text-muted">No moves yet.</p>
        ) : (
          <ol className="grid list-decimal gap-0.5 pl-6">
            {log.map(({ seq, event }) => (
              <li key={seq}>{describeEvent(event)}</li>
            ))}
          </ol>
        )}
      </div>
    </section>
  );
}
