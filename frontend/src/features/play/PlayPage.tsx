import { useId } from "react";

import type { MatchId } from "../../shared/api";
import type { Preferences } from "../../shared/preferences";
import { NewGameForm } from "./NewGameForm";
import { OpeningPreview } from "./OpeningPreview";

/** Props of {@link PlayPage}. */
export interface PlayPageProps {
  /** Called with the new match's id; the app opens its game room. */
  readonly onStarted: (matchId: MatchId) => void;
  /** The page's preferences, where the last opponent and format are remembered. */
  readonly preferences: Preferences;
}

/**
 * The play page (BG-26, BG-68): a new game against a bot of the catalogue or in hot-seat,
 * to points or for money, beside a preview of the board. The page knows no routes: it
 * reports the new match's id, and the app navigates.
 */
export function PlayPage({ onStarted, preferences }: PlayPageProps) {
  const headingId = useId();
  return (
    <div className="grid gap-4">
      <header className="mx-4 grid gap-1 rounded-2xl border border-ui-border bg-ui-surface px-6 py-4 sm:mx-0">
        <h1 className="text-[length:clamp(1.75rem,5vw,2.75rem)] leading-tight font-bold">
          Play backgammon
        </h1>
        <p className="text-ui-text-muted">
          Against one of the bots, from the weakest to the strongest, or with a friend
          on this device. You play as a guest: nothing to sign up for.
        </p>
      </header>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,28rem)_minmax(0,1fr)] lg:items-start">
        <section
          aria-labelledby={headingId}
          className="mx-4 grid gap-3 rounded-2xl border border-ui-border bg-ui-surface px-6 py-4 sm:mx-0"
        >
          <h2 id={headingId} className="text-xl font-bold">
            New game
          </h2>
          <NewGameForm onStarted={onStarted} preferences={preferences} />
        </section>
        <OpeningPreview />
      </div>
    </div>
  );
}
