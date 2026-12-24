import type { MatchId } from "../api/wire-ids";
import type { MatchSnapshot } from "../match/match-types";
import type { GameSession } from "./game-session";

/**
 * One {@link GameSession} per match, for the page's lifetime: the composition root
 * builds the registry once, and a game room's loader opens its match's session with the
 * snapshot it loaded over REST. Leaving and re-entering a room finds the same session,
 * which carries on from the last event it applied.
 */
export class GameSessions {
  readonly #sessions = new Map<MatchId, GameSession>();
  readonly #create: (matchId: MatchId) => GameSession;

  /**
   * @param create - Builds the session of a match, with its transport.
   */
  constructor(create: (matchId: MatchId) => GameSession) {
    this.#create = create;
  }

  /**
   * Returns the session of a snapshot's match, creating it on first use, and hands the
   * snapshot over to it (the session keeps the newer state).
   *
   * @param snapshot - The match as REST returned it.
   * @returns The match's session.
   */
  open(snapshot: MatchSnapshot): GameSession {
    const existing = this.#sessions.get(snapshot.matchId);
    const session = existing ?? this.#create(snapshot.matchId);
    if (existing === undefined) {
      this.#sessions.set(snapshot.matchId, session);
    }
    session.load(snapshot);
    return session;
  }
}
