import { useId } from "react";

import type { MatchId } from "../../shared/api";
import { ExhibitionForm } from "./ExhibitionForm";
import { type ArenaLinks, ExhibitionList } from "./ExhibitionList";

/** Props of {@link ArenaPage}. */
export interface ArenaPageProps {
  /** Called with the new match's id; the app opens its watch view. */
  readonly onStarted: (matchId: MatchId) => void;
  readonly links: ArenaLinks;
  /** How often the list asks again, in milliseconds; five seconds when left out. */
  readonly refreshMs?: number;
}

/**
 * The arena page (BG-71, FR-211, US-18): choose two bots, one for each side, from the
 * server's catalogue, start the match and watch them play, or open one of the matches
 * between bots that are playing now or finished lately. The page knows no routes: it
 * reports the new match's id and takes the app's links.
 */
export function ArenaPage({ onStarted, links, refreshMs }: ArenaPageProps) {
  const headingId = useId();
  return (
    <div className="grid gap-4">
      <header className="mx-4 grid gap-1 rounded-2xl border border-ui-border bg-ui-surface px-6 py-4 sm:mx-0">
        <h1 className="text-[length:clamp(1.75rem,5vw,2.75rem)] leading-tight font-bold">
          The arena
        </h1>
        <p className="text-ui-text-muted">
          Choose two bots and watch them play each other, move by move, or join a match
          that is already playing. You only watch: the bots decide, and nobody can move
          for them. A 1-point match takes a few minutes.
        </p>
      </header>
      <section
        aria-labelledby={headingId}
        className="mx-4 grid gap-3 rounded-2xl border border-ui-border bg-ui-surface px-6 py-4 sm:mx-0"
      >
        <h2 id={headingId} className="text-xl font-bold">
          Start a bot match
        </h2>
        <ExhibitionForm onStarted={onStarted} />
      </section>
      <ExhibitionList
        links={links}
        {...(refreshMs === undefined ? {} : { refreshMs })}
      />
    </div>
  );
}
