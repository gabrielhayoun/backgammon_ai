import { redirect } from "@tanstack/react-router";

import type { WatchFeel } from "../features/arena";
import { loadMatchAsGuest, type MatchId } from "../shared/api";
import type { WatchSession } from "../shared/game-session";
import type { AppContext } from "./app-context";

/** What the watch view's route loads. */
export interface WatchData {
  /** The match's watcher session, with the REST snapshot handed over to it. */
  readonly session: WatchSession;
  /** The view's animation queue over that session, the preferences and the sounds. */
  readonly feel: WatchFeel;
}

/**
 * Loads a watch view: the guest session (created on first use, which the watcher's
 * socket needs), then the match over REST, which an exhibition lets anyone read, and
 * whose snapshot opens a watcher session; the view then connects it. A match that is
 * already over goes to its replay instead (the socket is for matches in progress), and a
 * match the guest plays in goes to its game room (a seat is played, not watched). The
 * view's animation queue is built here, outside React (TZ421).
 *
 * @param context - The page's services.
 * @param matchId - The match to watch.
 * @returns The session and the view's feel.
 * @throws ApiError when the match cannot be loaded: `FORBIDDEN` for a match that is not
 *   an exhibition, `NOT_FOUND` for an unknown one.
 * @throws Redirect to the replay for a finished match, or to the game room for the
 *   guest's own.
 */
export async function loadWatch(
  context: AppContext,
  matchId: MatchId,
): Promise<WatchData> {
  const { me, value } = await loadMatchAsGuest(
    context.queryClient,
    context.api,
    matchId,
  );
  if (value.seats.white.id === me.id || value.seats.black.id === me.id) {
    // The guest's own match is played, not watched: nothing is watchable by its seat.
    // eslint-disable-next-line @typescript-eslint/only-throw-error
    throw redirect({ to: "/matches/$matchId", params: { matchId }, replace: true });
  }
  if (value.state.winner !== null) {
    // `redirect` returns the object that the router's loader contract wants thrown.
    // eslint-disable-next-line @typescript-eslint/only-throw-error
    throw redirect({
      to: "/matches/$matchId/replay",
      params: { matchId },
      replace: true,
    });
  }
  const session = context.watch(matchId);
  session.load(value);
  return {
    session,
    feel: {
      animations: context.animate(session, null),
      preferences: context.preferences,
      sounds: context.sounds,
    },
  };
}
