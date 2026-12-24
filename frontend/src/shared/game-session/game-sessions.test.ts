import { describe, expect, it } from "vitest";

import { FakeSocketServer } from "../../test/fake-socket";
import { ManualScheduler } from "../../test/manual-scheduler";
import { newMatchSnapshot } from "../../test/protocol-frames";
import type { MatchId } from "../api";
import { toMatchSnapshot } from "../match";
import { WsClient } from "../ws";
import { GameSession } from "./game-session";
import { GameSessions } from "./game-sessions";

function registry(): { readonly sessions: GameSessions; readonly created: MatchId[] } {
  const created: MatchId[] = [];
  const sessions = new GameSessions((matchId) => {
    created.push(matchId);
    return new GameSession({
      matchId,
      client: (lastSeq) =>
        new WsClient({
          url: `ws://localhost/ws/matches/${matchId}`,
          socketFactory: new FakeSocketServer().factory,
          scheduler: new ManualScheduler(),
          lastSeq,
          renewSession: () => Promise.resolve(),
        }),
    });
  });
  return { sessions, created };
}

describe("GameSessions", () => {
  it("creates a match's session on first use and loads the snapshot into it", () => {
    const { sessions, created } = registry();

    const session = sessions.open(toMatchSnapshot(newMatchSnapshot(3, "m-1")));

    expect(created).toEqual(["m-1"]);
    expect(session.matchId).toBe("m-1");
    expect(session.store.getState().seq).toBe(3);
  });

  it("returns the same session for the same match, loading newer snapshots", () => {
    const { sessions, created } = registry();
    const first = sessions.open(toMatchSnapshot(newMatchSnapshot(3, "m-1")));

    const again = sessions.open(toMatchSnapshot(newMatchSnapshot(8, "m-1")));
    const other = sessions.open(toMatchSnapshot(newMatchSnapshot(1, "m-2")));

    expect(again).toBe(first);
    expect(first.store.getState().seq).toBe(8);
    expect(other).not.toBe(first);
    expect(created).toEqual(["m-1", "m-2"]);
  });
});
