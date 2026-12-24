import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { FakeSocketServer } from "../../test/fake-socket";
import { ManualScheduler } from "../../test/manual-scheduler";
import { eventFrame, newMatchSnapshot } from "../../test/protocol-frames";
import { toMatchId } from "../api";
import { toMatchSnapshot } from "../match";
import { WsClient } from "../ws";
import { GameSession } from "./game-session";
import {
  useConnectedSession,
  useConnectionStatus,
  useSessionState,
} from "./use-game-session";

function sessionOver(server: FakeSocketServer): GameSession {
  const session = new GameSession({
    matchId: toMatchId("m-01a2a7ec"),
    client: (lastSeq) =>
      new WsClient({
        url: "ws://localhost/ws/matches/m-01a2a7ec",
        socketFactory: server.factory,
        scheduler: new ManualScheduler(),
        lastSeq,
        renewSession: () => Promise.resolve(),
      }),
  });
  session.load(toMatchSnapshot(newMatchSnapshot(7)));
  return session;
}

describe("the session hooks", () => {
  it("connect on mount and close with 1000 on unmount", () => {
    const server = new FakeSocketServer();
    const session = sessionOver(server);

    const { unmount } = renderHook(() => {
      useConnectedSession(session);
    });
    const connection = server.accept();

    expect(connection.sentOfType("hello")).toHaveLength(1);
    unmount();
    expect(connection.closedByClient?.code).toBe(1000);
    expect(session.connection.getState().status).toEqual({ kind: "closed" });
  });

  it("read the session's state and the connection's status, and follow them", () => {
    const server = new FakeSocketServer();
    const session = sessionOver(server);
    const { result } = renderHook(() => {
      useConnectedSession(session);
      return {
        seq: useSessionState(session, (state) => state.seq),
        status: useConnectionStatus(session),
      };
    });

    expect(result.current).toEqual({
      seq: 7,
      status: { kind: "connecting", attempt: 0 },
    });
    const connection = server.accept();
    act(() => {
      connection.deliver(eventFrame("event-dice-rolled", 8));
    });

    expect(result.current).toEqual({ seq: 8, status: { kind: "open" } });
  });
});
