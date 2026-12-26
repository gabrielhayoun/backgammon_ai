import { useQuery, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useId } from "react";

import {
  describeApiError,
  exhibitionsQueryOptions,
  type MatchId,
  toApiError,
  useApiClient,
} from "../../shared/api";
import type { Exhibition } from "../../shared/match";
import { BUTTON, PANEL } from "../../shared/match-ui";
import {
  exhibitionLabel,
  exhibitionStanding,
  formatStarted,
  linkLabel,
  PAID_NOTE,
} from "./arena-text";

/** A link the app builds with its router: where it goes, and its accessible name. */
export interface ExhibitionTarget {
  readonly matchId: MatchId;
  /** The link's accessible name, which starts with its visible words. */
  readonly label: string;
}

/**
 * The links the arena asks the app for: the pages know no routes, as the history page
 * knows none. Each builds a link with the given content.
 */
export interface ArenaLinks {
  /** To the watch view of an exhibition in progress. */
  readonly watch: (target: ExhibitionTarget, content: ReactNode) => ReactNode;
  /** To the replay of a finished exhibition. */
  readonly replay: (target: ExhibitionTarget, content: ReactNode) => ReactNode;
}

/** Props of {@link ExhibitionList}. */
export interface ExhibitionListProps {
  readonly links: ArenaLinks;
  /** How often the list asks again, in milliseconds; five seconds when left out. */
  readonly refreshMs?: number;
}

/**
 * The live and the recent exhibitions (BG-71, US-18): the ones playing now, with a link to
 * watch each live, and the last finished ones, with a link to replay each, newest first as
 * the server lists them. The list asks again by itself while it is open (TY711), and says
 * so when nothing is running. A paid model is said beside its match.
 */
export function ExhibitionList({ links, refreshMs }: ExhibitionListProps) {
  const queryClient = useQueryClient();
  const api = useApiClient();
  const list = useQuery(exhibitionsQueryOptions(queryClient, api, refreshMs));
  const headingId = useId();
  if (list.isPending) {
    return (
      <p role="status" className={PANEL}>
        Loading the matches…
      </p>
    );
  }
  if (list.isError && list.data === undefined) {
    return (
      <div role="alert" className={PANEL}>
        <p className="font-semibold">{describeApiError(toApiError(list.error))}</p>
        <button
          type="button"
          className={`justify-self-start ${BUTTON}`}
          onClick={() => void list.refetch()}
        >
          Try again
        </button>
      </div>
    );
  }
  const live = list.data.filter((entry) => entry.status === "in_progress");
  const finished = list.data.filter((entry) => entry.status === "finished");
  return (
    <section aria-labelledby={headingId} className={PANEL}>
      <h2 id={headingId} className="text-xl font-bold">
        Bot matches
      </h2>
      <h3 className="font-semibold">Playing now</h3>
      {live.length === 0 ? (
        <p className="text-ui-text-muted">
          No match between bots is running. Start one above.
        </p>
      ) : (
        <ul aria-label="Playing now" className="grid gap-2">
          {live.map((exhibition) => (
            <Line key={exhibition.matchId} exhibition={exhibition} links={links} />
          ))}
        </ul>
      )}
      {finished.length === 0 ? null : (
        <>
          <h3 className="font-semibold">Finished recently</h3>
          <ul aria-label="Finished recently" className="grid gap-2">
            {finished.map((exhibition) => (
              <Line key={exhibition.matchId} exhibition={exhibition} links={links} />
            ))}
          </ul>
        </>
      )}
      <p className="text-sm text-ui-text-muted">
        This list updates by itself while the page is open.
      </p>
    </section>
  );
}

interface LineProps {
  readonly exhibition: Exhibition;
  readonly links: ArenaLinks;
}

function Line({ exhibition, links }: LineProps) {
  const live = exhibition.status === "in_progress";
  const target = {
    matchId: exhibition.matchId,
    label: linkLabel(live ? "Watch" : "Replay", exhibition),
  };
  return (
    <li className="grid gap-1 rounded-xl border border-ui-border px-3 py-2 sm:grid-cols-[1fr_auto] sm:items-center">
      <div className="grid">
        <p className="font-semibold">{exhibitionLabel(exhibition)}</p>
        <p>{exhibitionStanding(exhibition)}</p>
        <p className="text-sm text-ui-text-muted">
          <time dateTime={exhibition.startedAt}>
            {`Started ${formatStarted(exhibition.startedAt)}`}
          </time>
          {exhibition.paid ? `. ${PAID_NOTE}` : null}
        </p>
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        {live ? links.watch(target, "Watch") : links.replay(target, "Replay")}
      </div>
    </li>
  );
}
