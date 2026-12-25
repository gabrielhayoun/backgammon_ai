import { type ReactNode } from "react";

import { MUTED, ratingsNote, useBotCatalogue } from "../../shared/match-setup";
import { BUTTON, PANEL } from "../../shared/match-ui";
import { LeaderboardTable } from "./LeaderboardTable";
import { pubevalNote } from "./leaderboard-text";

/** Props of {@link LeaderboardPage}. */
export interface LeaderboardPageProps {
  /** A link to the arena, where the bots can be watched. */
  readonly arenaLink: (content: ReactNode) => ReactNode;
}

/**
 * The leaderboard (BG-71, FR-312, FR-313, US-18): the bots of the server's catalogue
 * ranked by FIBS rating, beside their points per game against PubEval with the intervals.
 * The numbers are what the offline ratings run measured, and the page says how they were
 * made: relative, between these bots only, from a start of 1500. It ranks no person:
 * there are no accounts. A skeleton shows while the catalogue loads, and an error with
 * "Try again" when it fails.
 */
export function LeaderboardPage({ arenaLink }: LeaderboardPageProps) {
  const { view, catalogue } = useBotCatalogue();
  const run = catalogue?.run ?? null;
  const rated = catalogue?.bots.some((bot) => bot.rating !== null) === true;
  const games = Math.max(
    0,
    ...(catalogue?.bots.map((bot) => bot.rating?.vsPubEval?.games ?? 0) ?? []),
  );
  return (
    <div className="grid gap-4">
      <header className={PANEL}>
        <h1 className="text-[length:clamp(1.5rem,4vw,2.25rem)] leading-tight font-bold">
          Leaderboard
        </h1>
        <p className="text-ui-text-muted">
          How the bots compare. Only bots are ranked: nobody has an account. See them
          play in {arenaLink("the arena")}.
        </p>
        {run === null ? null : <p>{`Ratings report of ${run.asOf}.`}</p>}
      </header>
      {view.status === "loading" ? (
        <p role="status" className={PANEL}>
          Loading the ratings…
        </p>
      ) : null}
      {view.status === "failed" ? (
        <div role="alert" className={PANEL}>
          <p className="font-semibold">The ratings could not be loaded.</p>
          <p>{view.message}</p>
          <button
            type="button"
            className={`justify-self-start ${BUTTON}`}
            onClick={view.onRetry}
          >
            Try again
          </button>
        </div>
      ) : null}
      {view.status === "ready" ? (
        <section className={PANEL}>
          <LeaderboardTable catalogue={view.catalogue} />
          {rated && run !== null ? (
            <>
              <p className={MUTED}>{ratingsNote(run)}</p>
              <p className={MUTED}>{pubevalNote(games === 0 ? null : games)}</p>
            </>
          ) : (
            <p className={MUTED}>
              No ratings report is available yet, so no bot is rated.
            </p>
          )}
          {view.catalogue.bots.some((bot) => bot.rating === null) && rated ? (
            <p className={MUTED}>
              A bot without a rating did not play in the report&apos;s run.
            </p>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
