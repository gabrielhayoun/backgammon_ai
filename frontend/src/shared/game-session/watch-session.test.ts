import { describe, expect, expectTypeOf, it } from "vitest";

import { botMatchSnapshot, welcomeFrame } from "../../test/arena-fixtures";
import { commentedEvent, commentedSnapshot, wireLine } from "../../test/commentary";
import {
  errorFrame,
  eventFrame,
  newMatchSnapshot,
  presenceFrame,
  snapshotFrame,
} from "../../test/protocol-frames";
import { createTestWatch } from "../../test/watch-sessions";
import { toMatchSnapshot } from "../match";
import { GameSession } from "./game-session";
import { WatchSession } from "./watch-session";

function opened(snapshot = botMatchSnapshot(1)) {
  const test = createTestWatch(snapshot);
  test.session.connect(new AbortController().signal);
  const connection = test.server.accept();
  return { ...test, connection };
}

describe("WatchSession", () => {
  it("starts from the REST snapshot: the players, the match and the log", () => {
    const { session } = createTestWatch(botMatchSnapshot(1));

    const state = session.store.getState();

    expect(state.seq).toBe(1);
    expect(state.seats?.white.displayName).toBe("Claude Opus 5.5");
    expect(state.match?.score).toEqual({ white: 0, black: 0 });
    expect(state.perspective).toBe("white");
    expect(state.log).toEqual([]);
  });

  it("keeps a newer state when an older snapshot is loaded again", () => {
    const { session } = createTestWatch(botMatchSnapshot(5));

    session.load(toMatchSnapshot(botMatchSnapshot(3)));
    expect(session.store.getState().seq).toBe(5);

    session.load(toMatchSnapshot(botMatchSnapshot(8)));
    expect(session.store.getState().seq).toBe(8);
  });

  it("refuses the snapshot of another match", () => {
    const { session } = createTestWatch(botMatchSnapshot(1, "m-1"));

    expect(() => {
      session.load(toMatchSnapshot(newMatchSnapshot(1, "m-2")));
    }).toThrow(RangeError);
  });

  it("takes the players and the perspective from the welcome", () => {
    const { session, connection } = opened();

    connection.deliver(welcomeFrame());

    expect(session.store.getState().perspective).toBe("white");
    expect(session.store.getState().seats?.black.displayName).toBe("TD 1-ply");
  });

  it("applies events in order, keeps them in the log, and ignores one it has", () => {
    const { session, connection } = opened();

    connection.deliver(eventFrame("event-dice-rolled", 2));
    connection.deliver(eventFrame("event-dice-rolled", 2));
    connection.deliver(eventFrame("event-dice-rolled", 3));

    const state = session.store.getState();
    expect(state.seq).toBe(3);
    expect(state.log.map((entry) => entry.seq)).toEqual([2, 3]);
    expect(state.lastEvent?.seq).toBe(3);
  });

  it("says hello again, once, when an event skips a seq", () => {
    const { session, connection } = opened();

    connection.deliver(eventFrame("event-dice-rolled", 5));
    connection.deliver(eventFrame("event-dice-rolled", 6));

    expect(session.store.getState().seq).toBe(1);
    expect(connection.sent).toEqual([
      { type: "hello", protocol_version: 2, last_seq: 1 },
      { type: "hello", protocol_version: 2, last_seq: 1 },
    ]);
  });

  it("takes the presence and a snapshot, which empties the log", () => {
    const { session, connection } = opened();
    connection.deliver(eventFrame("event-dice-rolled", 2));

    connection.deliver(presenceFrame("online", "online"));
    connection.deliver(snapshotFrame(9));

    const state = session.store.getState();
    expect(state.presence).toEqual({ white: "online", black: "online" });
    expect(state.seq).toBe(9);
    expect(state.log).toEqual([]);
    expect(state.lastEvent).toBeNull();
  });

  it("resumes with its last seq after a reconnection", () => {
    const { session, connection, server, scheduler } = opened();
    connection.deliver(eventFrame("event-dice-rolled", 2));

    connection.drop(1006);
    scheduler.runNext();
    const second = server.accept();

    expect(second.sent).toEqual([{ type: "hello", protocol_version: 2, last_seq: 2 }]);
    expect(session.connection.getState().status).toEqual({ kind: "open" });
  });

  it("shows a refusal and an unreadable frame as notices, until dismissed", () => {
    const { session, connection } = opened();

    connection.deliver(errorFrame(null, "FORBIDDEN"));
    expect(session.store.getState().notice).toMatchObject({
      kind: "refusal",
      code: "FORBIDDEN",
    });

    connection.deliverText("{}");
    expect(session.store.getState().notice?.kind).toBe("invalid-frame");

    session.dismissNotice();
    expect(session.store.getState().notice).toBeNull();
  });

  it("sends nothing but hello, whatever the server does (TY600)", () => {
    const { connection, server } = opened();

    connection.deliver(welcomeFrame());
    connection.deliver(eventFrame("event-dice-rolled", 2));
    connection.deliver(eventFrame("event-dice-rolled", 5));
    connection.deliver(errorFrame(null, "FORBIDDEN"));
    connection.deliver(presenceFrame("online", "online"));

    for (const socket of server.connections) {
      expect(socket.sent.every((frame) => frame.type === "hello")).toBe(true);
    }
  });

  it("has no method that acts: its type has no act, send or decision", () => {
    expectTypeOf<WatchSession>().not.toHaveProperty("act");
    expectTypeOf<WatchSession>().not.toHaveProperty("send");
    expectTypeOf<WatchSession["store"]>().not.toEqualTypeOf<GameSession["store"]>();
    const { session } = createTestWatch();
    // @ts-expect-error TY600: a watcher session has no `act`, so the page cannot call it
    expect(session.act).toBeUndefined();
    expect("act" in session).toBe(false);
    expect("decision" in session.store.getState()).toBe(false);
    // The player's session, by contrast, can act.
    expectTypeOf<GameSession>().toHaveProperty("act");
  });
});

describe("WatchSession's commentary (BG-69)", () => {
  it("keeps what the bots said as a player's session does: in order, once each", () => {
    const { session, connection } = opened();

    connection.deliver(commentedEvent(2, wireLine(2, { side: "white" })));
    connection.deliver(commentedEvent(3, wireLine(3)));
    connection.deliver(
      commentedSnapshot(3, wireLine(2, { side: "white" }), wireLine(3)),
    );

    expect(
      session.store
        .getState()
        .commentary.map((each) => `${String(each.seq)}:${each.side}`),
    ).toEqual(["2:white", "3:black"]);
  });

  it("holds the recent lines of a snapshot that jumps ahead, and the lines before it", () => {
    const { session, connection } = opened();
    connection.deliver(commentedEvent(2, wireLine(2)));

    connection.deliver(commentedSnapshot(12, wireLine(9), wireLine(12)));

    expect(session.store.getState().commentary.map((each) => each.seq)).toEqual([
      2, 9, 12,
    ]);
  });

  it("starts with no lines", () => {
    const { session } = createTestWatch(botMatchSnapshot(1));

    expect(session.store.getState().commentary).toEqual([]);
  });
});
