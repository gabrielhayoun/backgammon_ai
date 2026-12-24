import { toMatchSnapshot } from "../shared/match";
import { GameSession } from "../shared/game-session";
import { toMatchId } from "../shared/api";
import { WsClient } from "../shared/ws";
import { commandIdSequence } from "./command-ids";
import { FakeSocketServer } from "./fake-socket";
import { ManualScheduler } from "./manual-scheduler";
import { newMatchSnapshot, type WireSnapshot } from "./protocol-frames";

/** A session over the fake socket, with its server and its clock. */
export interface TestSession {
  readonly session: GameSession;
  readonly server: FakeSocketServer;
  readonly scheduler: ManualScheduler;
}

/**
 * Creates a game session as the app does, over the fake socket and a manual clock, and
 * loads a REST snapshot into it.
 *
 * @param snapshot - The snapshot the room's loader would have loaded; the new match of
 *   the fixtures (Alice against Random) at `seq` 1 when left out.
 * @returns The session, the fake server it connects to, and the clock it waits on.
 */
export function createTestSession(
  snapshot: WireSnapshot = newMatchSnapshot(1),
): TestSession {
  const server = new FakeSocketServer();
  const scheduler = new ManualScheduler();
  const session = new GameSession({
    matchId: toMatchId(snapshot.match_id),
    client: (lastSeq) =>
      new WsClient({
        url: `ws://localhost:3000/ws/matches/${snapshot.match_id}`,
        socketFactory: server.factory,
        scheduler,
        lastSeq,
        renewSession: () => Promise.resolve(),
        random: () => 0,
        createCommandId: commandIdSequence(),
      }),
  });
  session.load(toMatchSnapshot(snapshot));
  return { session, server, scheduler };
}
