import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useEffect, useRef } from "react";

import {
  type ApiError,
  describeApiError,
  historyQueryOptions,
  type MatchId,
  toApiError,
  useApiClient,
} from "../../shared/api";
import type { MatchSummary } from "../../shared/match";
import { BUTTON, PANEL } from "../../shared/match-ui";
import {
  formatStarted,
  matchLabel,
  outcomeLine,
  replayLinkLabel,
  roomLinkLabel,
} from "./history-text";

/** A link the app builds with its router: where it goes, and its accessible name. */
export interface MatchLinkTarget {
  readonly matchId: MatchId;
  /** The link's accessible name, which starts with its visible words. */
  readonly label: string;
}

/**
 * The links the history page asks the app for (spec Q007): the page knows no routes, as
 * the play page knows none. Each builds a link with the given content.
 */
export interface HistoryLinks {
  /** To the replay of a match. */
  readonly replay: (target: MatchLinkTarget, content: ReactNode) => ReactNode;
  /** To the game room of a match in progress. */
  readonly room: (target: MatchLinkTarget, content: ReactNode) => ReactNode;
  /** To the page where a match starts. */
  readonly play: (content: ReactNode) => ReactNode;
}

/** Props of {@link HistoryPage}. */
export interface HistoryPageProps {
  readonly links: HistoryLinks;
}

/**
 * The history page (BG-45, US-10): the guest's own matches, newest first, page by page,
 * each with its format and opponent, how it stands or ended, when it started, a link to
 * its replay and, while it is played, to its game room. It says that the history belongs
 * to this browser (ADR-010), and what to do when there is none yet. The pages come from
 * TanStack Query, with the cursor each page names for the next.
 */
export function HistoryPage({ links }: HistoryPageProps) {
  const queryClient = useQueryClient();
  const api = useApiClient();
  const history = useInfiniteQuery(historyQueryOptions(queryClient, api));
  const list = useRef<HTMLOListElement>(null);
  // Where the first match of the page being loaded will be: it takes the focus once it is
  // there, so that a keyboard user lands on what is new (R001).
  const focusAt = useRef<number | null>(null);
  const matches = history.data?.pages.flatMap((page) => page.matches) ?? [];

  useEffect(() => {
    const target = focusAt.current;
    if (target !== null && matches.length > target) {
      list.current?.children[target]?.querySelector("a")?.focus();
      focusAt.current = null;
    }
  }, [matches.length]);

  function showOlder(): void {
    if (!history.isFetchingNextPage) {
      focusAt.current = matches.length;
      void history.fetchNextPage();
    }
  }

  return (
    <div className="grid gap-4">
      <header className={PANEL}>
        <h1 className="text-[length:clamp(1.5rem,4vw,2.25rem)] leading-tight font-bold">
          Match history
        </h1>
        <p className="text-ui-text-muted">
          Your matches against the Random bot and on this device, newest first.
        </p>
      </header>
      <p className={PANEL}>
        Your history belongs to this browser. You play as a guest, so clearing its
        cookies, or playing from another browser, starts a new and empty history.
      </p>
      {history.isPending ? (
        <p role="status" className={PANEL}>
          Loading your matches…
        </p>
      ) : history.isError && history.data === undefined ? (
        <Failure error={history.error} onRetry={() => void history.refetch()} />
      ) : matches.length === 0 ? (
        <p className={PANEL}>
          You have not played a match yet. {links.play("Start a game")} to see it here.
        </p>
      ) : (
        <section className={PANEL}>
          <ol ref={list} aria-label="Your matches" className="grid gap-2">
            {matches.map((summary) => (
              <HistoryRow key={summary.matchId} summary={summary} links={links} />
            ))}
          </ol>
          <p role="status" className="text-ui-text-muted">
            {history.isFetchingNextPage
              ? "Loading older matches…"
              : `Showing ${String(matches.length)} ${matches.length === 1 ? "match" : "matches"}.${history.hasNextPage ? "" : " These are all of them."}`}
          </p>
          {history.isFetchNextPageError ? (
            <p role="alert" className="font-semibold">
              {describeApiError(toApiError(history.error))}
            </p>
          ) : null}
          {history.hasNextPage ? (
            <button
              type="button"
              className={`justify-self-start ${BUTTON}`}
              aria-disabled={history.isFetchingNextPage}
              onClick={showOlder}
            >
              Show older matches
            </button>
          ) : null}
        </section>
      )}
    </div>
  );
}

interface FailureProps {
  readonly error: Error;
  readonly onRetry: () => void;
}

function Failure({ error, onRetry }: FailureProps) {
  const failure: ApiError = toApiError(error);
  return (
    <div role="alert" className={PANEL}>
      <p className="font-semibold">{describeApiError(failure)}</p>
      <button
        type="button"
        className={`justify-self-start ${BUTTON}`}
        onClick={onRetry}
      >
        Try again
      </button>
    </div>
  );
}

interface HistoryRowProps {
  readonly summary: MatchSummary;
  readonly links: HistoryLinks;
}

function HistoryRow({ summary, links }: HistoryRowProps) {
  const target = { matchId: summary.matchId };
  return (
    <li className="grid gap-1 rounded-xl border border-ui-border px-3 py-2 sm:grid-cols-[1fr_auto] sm:items-center">
      <div className="grid">
        <p className="font-semibold">{matchLabel(summary)}</p>
        <p>{outcomeLine(summary)}</p>
        <p className="text-sm text-ui-text-muted">
          <time dateTime={summary.startedAt}>{formatStarted(summary.startedAt)}</time>
        </p>
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        {links.replay({ ...target, label: replayLinkLabel(summary) }, "Replay")}
        {summary.status === "in_progress"
          ? links.room({ ...target, label: roomLinkLabel(summary) }, "Game room")
          : null}
      </div>
    </li>
  );
}
