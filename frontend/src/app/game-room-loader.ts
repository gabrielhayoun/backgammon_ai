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
}

/**
 * Loads a game room: the guest session (created on first use), then the match over
 * REST, whose snapshot opens the match's session; the room then connects it. Running it
 * again finds the same session, which keeps the newer state.
 *
 * @param context - The page's services.
 * @param matchId - The room's match.
 * @returns The guest and the session.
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
  return { me, session: context.games.open(value) };
}
