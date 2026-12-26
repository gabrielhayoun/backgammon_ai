import { useQuery, useQueryClient } from "@tanstack/react-query";

import { type MatchId, replayQueryOptions, useApiClient } from "../../shared/api";
import type { BotCatalogue } from "../../shared/match";
import { BUTTON, PANEL } from "../../shared/match-ui";
import { type ReplayLinks, ReplayViewer } from "./ReplayViewer";
import { describeReplayError } from "./replay-view";

export type { ReplayLinks } from "./ReplayViewer";

/** Props of {@link ReplayPage}. */
export interface ReplayPageProps {
  readonly matchId: MatchId;
  /**
   * The bot catalogue, which says which bot comments (BG-69); `null` while it loads or
   * when it could not be read.
   */
  readonly bots: BotCatalogue | null;
  /** The `seq` of the event the URL names, if any. */
  readonly frame: number | null;
  /** The viewer moved to the event with this `seq`: the app writes it in the URL. */
  readonly onFrameChange: (frame: number) => void;
  readonly links: ReplayLinks;
}

/**
 * The replay page (BG-45, US-10): it reads the match's whole replay as the guest through
 * TanStack Query, says that it is loading or why it failed (a match that is not the
 * guest's, or does not exist, will not change by itself, so only a failure of the
 * network or the server offers "Try again"), and then shows the viewer. The page knows
 * no routes: the frame and its changes belong to the app's URL.
 */
export function ReplayPage({
  matchId,
  bots,
  frame,
  onFrameChange,
  links,
}: ReplayPageProps) {
  const queryClient = useQueryClient();
  const api = useApiClient();
  const replay = useQuery(replayQueryOptions(queryClient, api, matchId));
  if (replay.isPending) {
    return (
      <p role="status" className={PANEL}>
        Loading the replay…
      </p>
    );
  }
  if (replay.isError) {
    const { text, retry } = describeReplayError(replay.error);
    return (
      <div role="alert" className={PANEL}>
        <p className="font-semibold">{text}</p>
        {retry ? (
          <button
            type="button"
            className={`justify-self-start ${BUTTON}`}
            onClick={() => void replay.refetch()}
          >
            Try again
          </button>
        ) : null}
        <span className="justify-self-start">{links.history("Match history")}</span>
      </div>
    );
  }
  return (
    <ReplayViewer
      replay={replay.data.value}
      me={replay.data.me}
      bots={bots}
      frame={frame}
      onFrameChange={onFrameChange}
      links={links}
    />
  );
}
