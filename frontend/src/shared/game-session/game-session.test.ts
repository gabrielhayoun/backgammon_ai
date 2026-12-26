import { describe, expect, it } from "vitest";

import { commandIdSequence } from "../../test/command-ids";
import { FakeSocketServer } from "../../test/fake-socket";
import { ManualScheduler } from "../../test/manual-scheduler";
import { commentedEvent, commentedSnapshot, wireLine } from "../../test/commentary";
import {
  ackFrame,
  decisionFrame,
  errorFrame,
  eventFrame,
  newMatchSnapshot,
  presenceFrame,
  snapshotFrame,
} from "../../test/protocol-frames";
import { toMatchId, toPlayId } from "../api";
import { toMatchSnapshot } from "../match";
import { WsClient } from "../ws";
import { GameSession } from "./game-session";

const MATCH_ID = toMatchId("m-01a2a7ec");
const FIRST_ID = "01a2a7ec-2200-7000-8000-000000000000";

function setup(options: { readonly loadSeq?: number } = {}) {
  const server = new FakeSocketServer();
  const scheduler = new ManualScheduler();
  const session = new GameSession({
    matchId: MATCH_ID,
    client: (lastSeq) =>
      new WsClient({
        url: "ws://localhost:3000/ws/matches/m-01a2a7ec",
        socketFactory: server.factory,
        scheduler,
        lastSeq,
        renewSession: () => Promise.resolve(),
        random: () => 0,
        createCommandId: commandIdSequence(),
      }),
  });
  if (options.loadSeq !== undefined) {
    session.load(toMatchSnapshot(newMatchSnapshot(options.loadSeq)));
  }
  const controller = new AbortController();
  session.connect(controller.signal);
  const connection = server.accept();
  const helloSeqs = () =>
    server.connections.flatMap((each) =>
      each.sentOfType("hello").map((hello) => hello.last_seq),
    );
  return { session, server, scheduler, controller, connection, helloSeqs };
}

async function settle(): Promise<void> {
  await Promise.resolve();
  await Promise.resolve();
}

describe("GameSession's state, in seq order", () => {
  it("starts empty, for its match", () => {
    const session = new GameSession({
      matchId: MATCH_ID,
      client: (lastSeq) =>
        new WsClient({
          url: "ws://test",
          socketFactory: new FakeSocketServer().factory,
          scheduler: new ManualScheduler(),
          lastSeq,
          renewSession: () => Promise.resolve(),
        }),
    });

    expect(session.store.getState()).toEqual({
      matchId: MATCH_ID,
      seats: null,
      seq: 0,
      match: null,
      lastEvent: null,
      log: [],
      commentary: [],
      decision: null,
      answering: null,
      presence: null,
      notice: null,
    });
    expect(session.connection.getState().status).toEqual({ kind: "idle" });
  });

  it("adopts a REST snapshot, and says hello with its seq", () => {
    const { session, helloSeqs } = setup({ loadSeq: 1 });

    expect(session.store.getState()).toMatchObject({
      seq: 1,
      seats: { white: { displayName: "Alice" }, black: { displayName: "Random" } },
      match: { phase: "game_over", game: null },
    });
    expect(helloSeqs()).toEqual([1]);
  });

  it("adopts only REST snapshots that are newer than what it has", () => {
    const { session } = setup({ loadSeq: 5 });

    session.load(toMatchSnapshot(newMatchSnapshot(3)));
    expect(session.store.getState().seq).toBe(5);
    session.load(toMatchSnapshot(newMatchSnapshot(9)));
    expect(session.store.getState().seq).toBe(9);
  });

  it("refuses a snapshot of another match", () => {
    const { session } = setup();

    expect(() => {
      session.load(toMatchSnapshot(newMatchSnapshot(2, "m-other")));
    }).toThrow(RangeError);
  });

  it("applies the next event: its state, its seq and the event", () => {
    const { session, connection } = setup({ loadSeq: 7 });

    connection.deliver(eventFrame("event-dice-rolled", 8));

    expect(session.store.getState()).toMatchObject({
      seq: 8,
      match: { phase: "awaiting_play", game: { dice: [5, 2] } },
      lastEvent: {
        seq: 8,
        event: { type: "dice_rolled", side: "black", dice: [5, 2] },
      },
    });
  });

  it("ignores an event it has already applied", () => {
    const { session, connection, helloSeqs } = setup({ loadSeq: 7 });
    connection.deliver(eventFrame("event-dice-rolled", 8));
    const before = session.store.getState();

    connection.deliver(eventFrame("event-play-made", 8));
    connection.deliver(eventFrame("event-play-made", 3));

    expect(session.store.getState()).toBe(before);
    expect(helloSeqs()).toEqual([7]);
  });

  it("does not apply an event after a gap, and says hello once until the catch-up", () => {
    const { session, connection, helloSeqs } = setup({ loadSeq: 7 });

    connection.deliver(eventFrame("event-play-made", 10));
    connection.deliver(eventFrame("event-dice-rolled", 11));

    expect(session.store.getState().seq).toBe(7);
    expect(helloSeqs()).toEqual([7, 7]);

    connection.deliver(eventFrame("event-dice-rolled", 8));
    connection.deliver(eventFrame("event-play-made", 10));

    expect(session.store.getState().seq).toBe(8);
    expect(helloSeqs()).toEqual([7, 7, 8]);
  });

  it("asks again after a gap once the presence that ends a catch-up has come", () => {
    const { connection, helloSeqs } = setup({ loadSeq: 7 });

    connection.deliver(eventFrame("event-play-made", 10));
    connection.deliver(presenceFrame("online", "online"));
    connection.deliver(eventFrame("event-play-made", 10));

    expect(helloSeqs()).toEqual([7, 7, 7]);
  });

  it("takes a snapshot whole, even behind its own seq", () => {
    const { session, connection } = setup({ loadSeq: 7 });
    connection.deliver(eventFrame("event-dice-rolled", 8));
    connection.deliver(eventFrame("event-play-made", 9));

    connection.deliver(snapshotFrame(4));

    expect(session.store.getState()).toMatchObject({
      seq: 4,
      seats: { white: { id: "u-alice" } },
      match: { phase: "turn_start", game: { cube: { value: 2, owner: "white" } } },
      lastEvent: null,
    });
  });

  it("logs the events it applies, until a snapshot replaces them (BG-27)", () => {
    const { session, connection } = setup({ loadSeq: 7 });

    connection.deliver(eventFrame("event-dice-rolled", 8));
    connection.deliver(eventFrame("event-play-made", 9));
    connection.deliver(eventFrame("event-play-made", 9));

    expect(
      session.store.getState().log.map(({ seq, event }) => [seq, event.type]),
    ).toEqual([
      [8, "dice_rolled"],
      [9, "play_made"],
    ]);
    connection.deliver(snapshotFrame(12));
    expect(session.store.getState().log).toEqual([]);
  });

  it("keeps the presence", () => {
    const { session, connection } = setup();

    connection.deliver(presenceFrame("online", "offline"));

    expect(session.store.getState().presence).toEqual({
      white: "online",
      black: "offline",
    });
  });
});

describe("GameSession's pending decision", () => {
  it("holds the decision of the current turn", () => {
    const { session, connection } = setup({ loadSeq: 5 });

    connection.deliver(decisionFrame("decision-turn", 5));

    expect(session.store.getState().decision).toMatchObject({
      turnId: 5,
      kind: "turn",
      side: "black",
      actions: ["roll", "offer_double", "offer_resign"],
    });
  });

  it("holds a play decision with its graph", () => {
    const { session, connection } = setup({ loadSeq: 4 });

    connection.deliver(decisionFrame("decision-play", 4));

    const { decision } = session.store.getState();
    expect(decision?.kind).toBe("play");
    expect(decision?.kind === "play" ? decision.graph.plays.length : 0).toBeGreaterThan(
      1,
    );
  });

  it("ignores a decision the events have overtaken", () => {
    const { session, connection, helloSeqs } = setup({ loadSeq: 7 });

    connection.deliver(decisionFrame("decision-turn", 5));

    expect(session.store.getState().decision).toBeNull();
    expect(helloSeqs()).toEqual([7]);
  });

  it("resyncs on a decision ahead of its events", () => {
    const { session, connection, helloSeqs } = setup({ loadSeq: 3 });

    connection.deliver(decisionFrame("decision-turn", 5));

    expect(session.store.getState().decision).toBeNull();
    expect(helloSeqs()).toEqual([3, 3]);
  });

  it("drops the decision once an event overtakes it", () => {
    const { session, connection } = setup({ loadSeq: 7 });
    connection.deliver(decisionFrame("decision-turn", 7, "white"));

    connection.deliver(eventFrame("event-dice-rolled", 8));

    expect(session.store.getState().decision).toBeNull();
  });

  it("keeps the decision across a snapshot of the same turn, and drops it across another", () => {
    const { session, connection } = setup({ loadSeq: 7 });
    connection.deliver(decisionFrame("decision-turn", 7, "white"));

    connection.deliver(snapshotFrame(7));
    expect(session.store.getState().decision?.turnId).toBe(7);

    connection.deliver(snapshotFrame(9));
    expect(session.store.getState().decision).toBeNull();
  });

  it("forgets the decision when a new connection opens, until the server resends it", () => {
    const { session, server, scheduler, connection } = setup({ loadSeq: 7 });
    connection.deliver(decisionFrame("decision-turn", 7, "white"));

    connection.drop(1012);
    expect(session.store.getState().decision?.turnId).toBe(7);
    scheduler.runNext();
    server.accept();

    expect(session.store.getState().decision).toBeNull();
  });
});

describe("GameSession's actions", () => {
  it("sends a command for the pending decision, with its turn", () => {
    const { session, connection } = setup({ loadSeq: 7 });
    connection.deliver(decisionFrame("decision-turn", 7, "white"));

    session.act({ type: "roll" });

    expect(connection.sentOfType("roll")).toEqual([
      { type: "roll", cmd_id: FIRST_ID, turn_id: 7 },
    ]);
    expect(session.store.getState().answering).toBe(7);
  });

  it("sends nothing without a decision, or for an action the decision does not list", () => {
    const { session, connection } = setup({ loadSeq: 7 });

    session.act({ type: "roll" });
    connection.deliver(decisionFrame("decision-turn-cube-owned", 7));
    session.act({ type: "offer_double" });
    session.act({ type: "submit_play", playId: toPlayId(0) });

    expect(connection.sent.map((frame) => frame.type)).toEqual(["hello"]);
  });

  it("sends one command per decision, however often the player clicks", () => {
    const { session, connection } = setup({ loadSeq: 7 });
    connection.deliver(decisionFrame("decision-turn", 7, "white"));

    session.act({ type: "roll" });
    session.act({ type: "roll" });
    session.act({ type: "offer_double" });

    expect(connection.sent.map((frame) => frame.type)).toEqual(["hello", "roll"]);
  });

  it("is free to answer the next decision before the last command's ack", async () => {
    const { session, connection } = setup({ loadSeq: 7 });
    connection.deliver(decisionFrame("decision-turn", 7, "white"));
    session.act({ type: "roll" });

    connection.deliver(eventFrame("event-dice-rolled", 8));
    connection.deliver(decisionFrame("decision-play", 8));
    session.act({ type: "submit_play", playId: toPlayId(2) });
    connection.deliver(ackFrame(FIRST_ID));
    await settle();

    expect(connection.sent.map((frame) => frame.type)).toEqual([
      "hello",
      "roll",
      "submit_play",
    ]);
    expect(session.store.getState().answering).toBe(8);
  });

  it("is free again once the command is applied", async () => {
    const { session, connection } = setup({ loadSeq: 7 });
    connection.deliver(decisionFrame("decision-turn", 7, "white"));
    session.act({ type: "roll" });

    connection.deliver(ackFrame(FIRST_ID));
    await settle();

    expect(session.store.getState().answering).toBeNull();
  });

  it("explains a refused command, and resyncs", async () => {
    const { session, connection, helloSeqs } = setup({ loadSeq: 7 });
    connection.deliver(decisionFrame("decision-turn", 7, "white"));
    session.act({ type: "roll" });

    connection.deliver(errorFrame(FIRST_ID, "STALE_TURN", "turn 7 is over"));
    await settle();

    expect(session.store.getState()).toMatchObject({
      answering: null,
      notice: {
        kind: "refusal",
        code: "STALE_TURN",
        text: "That came too late: the game had already moved on.",
      },
    });
    expect(helloSeqs()).toEqual([7, 7]);
  });

  it("explains a refusal that answers no command, and resyncs", () => {
    const { session, connection, helloSeqs } = setup({ loadSeq: 7 });

    connection.deliver(errorFrame(null, "INVALID_MESSAGE", "unreadable"));

    expect(session.store.getState().notice).toMatchObject({
      kind: "refusal",
      code: "INVALID_MESSAGE",
    });
    expect(helloSeqs()).toEqual([7, 7]);
  });

  it("does not resync after an unsupported protocol version: the server closes", () => {
    const { session, connection, helloSeqs } = setup({ loadSeq: 7 });

    connection.deliver(errorFrame(null, "UNSUPPORTED_PROTOCOL_VERSION", "version 2"));

    expect(session.store.getState().notice).toMatchObject({
      code: "UNSUPPORTED_PROTOCOL_VERSION",
      text: "This page is out of date: reload it.",
    });
    expect(helloSeqs()).toEqual([7]);
  });

  it("reports a frame it cannot read, without a resync", () => {
    const { session, connection, helloSeqs } = setup({ loadSeq: 7 });

    connection.deliverText("{");

    expect(session.store.getState().notice).toEqual({
      kind: "invalid-frame",
      text: "The server sent something this page can't read. If the game looks wrong, reload the page.",
      issues: [{ path: "value", message: expect.stringMatching(/JSON/) as unknown }],
    });
    expect(helloSeqs()).toEqual([7]);
  });

  it("dismisses the notice", () => {
    const { session, connection } = setup();
    connection.deliver(errorFrame(null, "INTERNAL_ERROR"));

    session.dismissNotice();

    expect(session.store.getState().notice).toBeNull();
  });

  it("is free again when the client stops for good before an answer", async () => {
    const { session, connection } = setup({ loadSeq: 7 });
    connection.deliver(decisionFrame("decision-turn", 7, "white"));
    session.act({ type: "roll" });

    connection.drop(4404);
    await settle();

    expect(session.store.getState().answering).toBeNull();
    expect(session.connection.getState().status).toEqual({
      kind: "refused",
      reason: "not-found",
    });
  });
});

describe("GameSession's commentary (BG-69)", () => {
  const texts = (session: GameSession) =>
    session.store
      .getState()
      .commentary.map((each) => `${String(each.seq)}:${each.kind}`);

  it("keeps the lines of the events it applies, in order, beside the log", () => {
    const { session, connection } = setup({ loadSeq: 1 });

    connection.deliver(eventFrame("event-dice-rolled", 2));
    connection.deliver(commentedEvent(3, wireLine(3)));
    connection.deliver(
      commentedEvent(
        4,
        wireLine(4),
        wireLine(4, { kind: "analysis", text: "TD: wins 51%" }),
      ),
    );

    expect(texts(session)).toEqual(["3:comment", "4:comment", "4:analysis"]);
    expect(session.store.getState().log).toHaveLength(3);
  });

  it("ignores the lines of an event it has already applied", () => {
    const { session, connection } = setup({ loadSeq: 1 });

    connection.deliver(commentedEvent(2, wireLine(2)));
    connection.deliver(commentedEvent(2, wireLine(2, { text: "again" })));

    expect(session.store.getState().commentary.map((each) => each.text)).toEqual([
      "Comment on event 2.",
    ]);
  });

  it("takes the recent lines of a snapshot and keeps each line once when events bring it again", () => {
    const { session, connection } = setup({ loadSeq: 1 });

    connection.deliver(commentedSnapshot(10, wireLine(6), wireLine(10)));
    connection.deliver(commentedEvent(11, wireLine(11)));
    // A resynchronisation repeats what the snapshot carried.
    connection.deliver(commentedSnapshot(11, wireLine(10), wireLine(11)));

    expect(texts(session)).toEqual(["6:comment", "10:comment", "11:comment"]);
  });

  it("keeps the lines held before a snapshot that jumps over a gap", () => {
    const { session, connection } = setup({ loadSeq: 1 });
    connection.deliver(commentedEvent(2, wireLine(2)));

    connection.deliver(commentedSnapshot(9, wireLine(6), wireLine(8)));

    expect(texts(session)).toEqual(["2:comment", "6:comment", "8:comment"]);
    expect(session.store.getState().log).toEqual([]);
  });

  it("does not keep the lines of an event it asks for again after a gap", () => {
    const { session, connection, helloSeqs } = setup({ loadSeq: 1 });

    connection.deliver(commentedEvent(4, wireLine(4)));

    expect(texts(session)).toEqual([]);
    expect(helloSeqs()).toEqual([1, 1]);
  });

  it("says nothing for a match whose bots said nothing", () => {
    const { session, connection } = setup({ loadSeq: 1 });

    connection.deliver(eventFrame("event-dice-rolled", 2));

    expect(session.store.getState().commentary).toEqual([]);
  });
});
