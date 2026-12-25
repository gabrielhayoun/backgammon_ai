import { toMatchId } from "../shared/api";
import { WatchSession } from "../shared/game-session";
import { toMatchSnapshot } from "../shared/match";
import { WatchClient } from "../shared/ws";
import { botMatchSnapshot } from "./arena-fixtures";
import { FakeSocketServer } from "./fake-socket";
import { ManualScheduler } from "./manual-scheduler";
import type { WireSnapshot } from "./protocol-frames";

/** A watcher session over the fake socket, with its server and its clock. */
export interface TestWatch {
  readonly session: WatchSession;
  readonly server: FakeSocketServer;
  readonly scheduler: ManualScheduler;
  /** How many times the session asked for a new guest session (after a 4401). */
  readonly renewals: { count: number };
}

/**
 * Creates a watcher session as the app does, over the fake socket and a manual clock, and
 * loads a REST snapshot into it.
 *
 * @param snapshot - The snapshot the route's loader would have loaded; the exhibition of
 *   the fixtures (two bots) at `seq` 1 when left out.
 * @returns The session, the fake server it connects to, and the clock it waits on.
 */
export function createTestWatch(
  snapshot: WireSnapshot = botMatchSnapshot(1),
): TestWatch {
  const server = new FakeSocketServer();
  const scheduler = new ManualScheduler();
  const renewals = { count: 0 };
  const session = new WatchSession({
    matchId: toMatchId(snapshot.match_id),
    client: (lastSeq) =>
      new WatchClient({
        url: `ws://localhost:3000/ws/matches/${snapshot.match_id}`,
        socketFactory: server.factory,
        scheduler,
        lastSeq,
        renewSession: () => {
          renewals.count += 1;
          return Promise.resolve();
        },
        random: () => 0,
      }),
  });
  session.load(toMatchSnapshot(snapshot));
  return { session, server, scheduler, renewals };
}
