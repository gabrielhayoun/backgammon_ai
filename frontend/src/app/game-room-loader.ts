import type { GameFeel } from "../features/game";
import { loadMatchAsGuest, type MatchId } from "../shared/api";
import type { GameSession } from "../shared/game-session";
import type { User } from "../shared/match";
import type { AppContext } from "./app-context";

/** What the game room's route loads. */
export interface GameRoomData {
  /** The guest this page plays as. */
  readonly me: User;
  /** The match's session, with the REST snapshot handed over to it. */
  readonly session: GameSession;
  /** The room's animation queue over that session, the preferences and the sounds. */
  readonly feel: GameFeel;
}

/**
 * Loads a game room: the guest session (created on first use), then the match over
 * REST, whose snapshot opens the match's session; the room then connects it. Running it
 * again finds the same session, which keeps the newer state. The room's animation queue
 * is built here, outside React (TZ421, BG-28).
 *
 * @param context - The page's services.
 * @param matchId - The room's match.
 * @returns The guest, the session and the room's feel.
 * @throws ApiError when the match cannot be loaded (`FORBIDDEN` for another's match).
 */
export async function loadGameRoom(
  context: AppContext,
  matchId: MatchId,
): Promise<GameRoomData> {
  const { me, value } = await loadMatchAsGuest(
    context.queryClient,
    context.api,
    matchId,
  );
  const session = context.games.open(value);
  return {
    me,
    session,
    feel: {
      animations: context.animate(session, me),
      preferences: context.preferences,
      sounds: context.sounds,
    },
  };
}
