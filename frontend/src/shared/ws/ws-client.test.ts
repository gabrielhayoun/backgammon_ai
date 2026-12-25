import { describe, expect, it } from "vitest";

import { commandIdSequence } from "../../test/command-ids";
import { FakeSocketServer } from "../../test/fake-socket";
import { ManualScheduler } from "../../test/manual-scheduler";
import {
  ackFrame,
  errorFrame,
  eventFrame,
  presenceFrame,
} from "../../test/protocol-frames";
import { toPlayId, toTurnId } from "../api";
import type { MatchMessage } from "../match";
import { type CommandOutcome, type WsClientEvents, WsClient } from "./ws-client";

const URL = "ws://localhost:3000/ws/matches/m-1";
const TURN = toTurnId(6);
const ROLL = { type: "roll" } as const;

/** The first ids of {@link commandIdSequence}. */
const FIRST_ID = "01a2a7ec-2200-7000-8000-000000000000";
const SECOND_ID = "01a2a7ec-2201-7000-8000-000000000000";

interface Setup {
  readonly client: WsClient;
  readonly server: FakeSocketServer;
  readonly scheduler: ManualScheduler;
  readonly controller: AbortController;
  readonly heard: { [K in keyof WsClientEvents]: WsClientEvents[K][] };
  readonly renewals: { count: number; fail: boolean };
  readonly setLastSeq: (seq: number) => void;
}

function setup(options: { readonly connect?: boolean } = {}): Setup {
  const server = new FakeSocketServer();
  const scheduler = new ManualScheduler();
  const renewals = { count: 0, fail: false };
  let lastSeq = 0;
  const client = new WsClient({
    url: URL,
    socketFactory: server.factory,
    scheduler,
    lastSeq: () => lastSeq,
    renewSession: () => {
      renewals.count += 1;
      return renewals.fail
        ? Promise.reject(new Error("the API is down"))
        : Promise.resolve();
    },
    random: () => 0,
    createCommandId: commandIdSequence(),
  });
  const heard: Setup["heard"] = {
    opened: [],
    message: [],
    refusal: [],
    invalidFrame: [],
  };
  client.on("opened", (payload) => heard.opened.push(payload));
  client.on("message", (payload) => heard.message.push(payload));
  client.on("refusal", (payload) => heard.refusal.push(payload));
  client.on("invalidFrame", (payload) => heard.invalidFrame.push(payload));
  const controller = new AbortController();
  if (options.connect !== false) {
    client.connect(controller.signal);
  }
  return {
    client,
    server,
    scheduler,
    controller,
    heard,
    renewals,
    setLastSeq: (seq) => {
      lastSeq = seq;
    },
  };
}

/** Lets the promise callbacks queued so far run. */
async function settle(): Promise<void> {
  await Promise.resolve();
  await Promise.resolve();
}

describe("WsClient's connection", () => {
  it("is idle until connected", () => {
    const { client, server } = setup({ connect: false });

    expect(client.store.getState().status).toEqual({ kind: "idle" });
    expect(server.connections).toHaveLength(0);
  });

  it("opens the match's URL, then says hello with the last applied seq", () => {
    const { client, server, setLastSeq, heard } = setup();
    setLastSeq(7);

    expect(server.last.url).toBe(URL);
    expect(client.store.getState().status).toEqual({ kind: "connecting", attempt: 0 });

    const connection = server.accept();

    expect(client.store.getState().status).toEqual({ kind: "open" });
    expect(connection.sent).toEqual([
      { type: "hello", protocol_version: 2, last_seq: 7 },
    ]);
    expect(heard.opened).toEqual([{ reconnect: false }]);
  });

  it("emits the match's messages, mapped", () => {
    const { server, heard } = setup();
    const connection = server.accept();

    connection.deliver(presenceFrame("online", "online"));
    connection.deliver(eventFrame("event-dice-rolled", 8));

    expect(heard.message.map((message: MatchMessage) => message.type)).toEqual([
      "presence",
      "event",
    ]);
    expect(heard.message[0]).toEqual({
      type: "presence",
      presence: { white: "online", black: "online" },
    });
  });

  it("reports a frame it cannot read, and never emits it as a message", () => {
    const { server, heard } = setup();
    const connection = server.accept();

    connection.deliverText('{"type":"presence","white":"away","black":"online"}');

    expect(heard.message).toEqual([]);
    expect(heard.invalidFrame).toEqual([
      { issues: [{ path: "white", message: expect.any(String) as unknown }] },
    ]);
  });

  it("sends hello again on a resync, only while open", () => {
    const { client, server, setLastSeq } = setup();

    expect(client.resync()).toBe(false);
    const connection = server.accept();
    setLastSeq(12);

    expect(client.resync()).toBe(true);
    expect(connection.sentOfType("hello").map((hello) => hello.last_seq)).toEqual([
      0, 12,
    ]);
  });

  it("closes with 1000 and stops when its signal aborts", () => {
    const { client, server, controller, scheduler } = setup();
    const connection = server.accept();

    controller.abort();
    connection.drop(1006);

    expect(connection.closedByClient).toEqual({ code: 1000, reason: "left the match" });
    expect(client.store.getState().status).toEqual({ kind: "closed" });
    expect(scheduler.pending).toEqual([]);
    expect(server.connections).toHaveLength(1);
  });

  it("does nothing when its signal has already aborted", () => {
    const { client, server } = setup({ connect: false });

    client.connect(AbortSignal.abort());

    expect(server.connections).toHaveLength(0);
    expect(client.store.getState().status).toEqual({ kind: "idle" });
  });

  it("refuses a second connect while connected, and connects again after an abort", () => {
    const { client, server, controller, heard } = setup();
    server.accept();

    expect(() => {
      client.connect(new AbortController().signal);
    }).toThrow(/already connected/);

    controller.abort();
    client.connect(new AbortController().signal);
    server.accept();

    expect(server.connections).toHaveLength(2);
    expect(heard.opened).toEqual([{ reconnect: false }, { reconnect: true }]);
  });

  it("ignores what a connection it has replaced still reports", () => {
    const { server, scheduler, heard } = setup();
    const first = server.accept();
    first.drop(1006);
    scheduler.runNext();
    const second = server.accept();

    first.deliver(presenceFrame("online", "offline"));
    first.open();
    first.drop(4404);

    expect(heard.message).toEqual([]);
    expect(heard.opened).toHaveLength(2);
    expect(second.sentOfType("hello")).toHaveLength(1);
  });
});

describe("WsClient's reconnections", () => {
  it.each([1006, 1011, 1012, 1000, 1001])(
    "reconnects after a growing backoff on %i",
    (code) => {
      const { client, server, scheduler } = setup();
      server.accept().drop(code);

      expect(client.store.getState().status).toEqual({
        kind: "waiting",
        attempt: 1,
        delayMs: 250,
      });
      expect(scheduler.pending).toEqual([250]);

      scheduler.advance(250);
      expect(server.connections).toHaveLength(2);
      expect(client.store.getState().status).toEqual({
        kind: "connecting",
        attempt: 1,
      });

      server.last.drop(1006);
      expect(scheduler.pending).toEqual([500]);
      scheduler.advance(500);
      server.last.drop(1006);
      expect(scheduler.pending).toEqual([1000]);
    },
  );

  it("counts a connection that never opened as a failed attempt", () => {
    const { server, scheduler } = setup();

    server.last.drop(1006);
    scheduler.runNext();
    server.last.drop(1006);

    expect(scheduler.pending).toEqual([500]);
  });

  it("starts its backoff again once a connection delivers a valid frame", () => {
    const { server, scheduler } = setup();
    server.last.drop(1006);
    scheduler.runNext();
    server.last.drop(1006);
    scheduler.runNext();

    const connection = server.accept();
    connection.deliver(presenceFrame("online", "online"));
    connection.drop(1012);

    expect(scheduler.pending).toEqual([250]);
  });

  it("reconnects at once on 1013, and catches up with hello", () => {
    const { server, scheduler, setLastSeq } = setup();
    server.accept();
    setLastSeq(40);

    server.last.drop(1013);

    expect(scheduler.pending).toEqual([]);
    expect(server.connections).toHaveLength(2);
    expect(server.accept().sent).toEqual([
      { type: "hello", protocol_version: 2, last_seq: 40 },
    ]);
  });

  it("renews the guest session on 4401, then reconnects", async () => {
    const { client, server, scheduler, renewals } = setup();

    server.accept().drop(4401);
    expect(client.store.getState().status).toEqual({ kind: "renewing-session" });
    await settle();

    expect(renewals.count).toBe(1);
    expect(client.store.getState().status).toMatchObject({ kind: "waiting" });
    scheduler.runNext();
    expect(server.connections).toHaveLength(2);
  });

  it("waits and tries again when the renewal fails", async () => {
    const { client, server, scheduler, renewals } = setup();
    renewals.fail = true;

    server.accept().drop(4401);
    await settle();

    expect(client.store.getState().status).toMatchObject({
      kind: "waiting",
      attempt: 1,
    });
    scheduler.runNext();
    server.last.drop(4401);
    await settle();
    expect(renewals.count).toBe(2);
    expect(scheduler.pending).toEqual([500]);
  });

  it("stays stopped when its signal aborts during the renewal", async () => {
    const { client, server, scheduler, controller } = setup();

    server.accept().drop(4401);
    controller.abort();
    await settle();

    expect(client.store.getState().status).toEqual({ kind: "closed" });
    expect(scheduler.pending).toEqual([]);
    expect(server.connections).toHaveLength(1);
  });

  it("cancels a waiting reconnection when its signal aborts", () => {
    const { client, server, scheduler, controller } = setup();
    server.accept().drop(1011);

    controller.abort();

    expect(scheduler.pending).toEqual([]);
    expect(client.store.getState().status).toEqual({ kind: "closed" });
  });

  it.each([
    { code: 4403, reason: "forbidden" },
    { code: 4404, reason: "not-found" },
    { code: 4426, reason: "outdated" },
    { code: 4429, reason: "limit-reached" },
    { code: 1009, reason: "frame-too-large" },
  ] as const)("stops for good on $code ($reason)", async ({ code, reason }) => {
    const { client, server, scheduler } = setup();
    server.accept();
    const outcome = client.send(ROLL, TURN);

    server.last.drop(code);

    expect(client.store.getState().status).toEqual({ kind: "refused", reason });
    expect(scheduler.pending).toEqual([]);
    expect(server.connections).toHaveLength(1);
    await expect(outcome).resolves.toEqual({ kind: "dropped" });
  });
});

describe("WsClient's commands", () => {
  it("sends a command with a new UUIDv7 and the decision's turn", () => {
    const { client, server } = setup();
    const connection = server.accept();

    void client.send(ROLL, TURN);
    void client.send({ type: "submit_play", playId: toPlayId(3) }, toTurnId(7));

    expect(connection.sent.slice(1)).toEqual([
      { type: "roll", cmd_id: FIRST_ID, turn_id: 6 },
      { type: "submit_play", cmd_id: SECOND_ID, turn_id: 7, play_id: 3 },
    ]);
  });

  it("resolves a command with its ack, duplicate or not", async () => {
    const { client, server } = setup();
    const connection = server.accept();
    const first = client.send(ROLL, TURN);
    const second = client.send(ROLL, TURN);

    connection.deliver(ackFrame(SECOND_ID, true));
    connection.deliver(ackFrame(FIRST_ID));

    await expect(first).resolves.toEqual<CommandOutcome>({
      kind: "applied",
      duplicate: false,
    });
    await expect(second).resolves.toEqual<CommandOutcome>({
      kind: "applied",
      duplicate: true,
    });
  });

  it("resolves a command with the error that carries its id", async () => {
    const { client, server, heard } = setup();
    const connection = server.accept();
    const outcome = client.send(ROLL, TURN);

    connection.deliver(errorFrame(FIRST_ID, "STALE_TURN", "turn 6 is over"));

    await expect(outcome).resolves.toEqual<CommandOutcome>({
      kind: "refused",
      code: "STALE_TURN",
      message: "turn 6 is over",
    });
    expect(heard.refusal).toEqual([]);
  });

  it("reports an error that answers no pending command as a refusal", () => {
    const { server, heard } = setup();
    const connection = server.accept();

    connection.deliver(errorFrame(null, "INVALID_MESSAGE", "unreadable"));
    connection.deliver(errorFrame(FIRST_ID, "STALE_TURN", "late"));

    expect(heard.refusal).toEqual([
      { cmdId: null, code: "INVALID_MESSAGE", message: "unreadable" },
      { cmdId: FIRST_ID, code: "STALE_TURN", message: "late" },
    ]);
  });

  it("ignores an ack for a command it does not know", () => {
    const { server, heard } = setup();
    const connection = server.accept();

    connection.deliver(ackFrame(FIRST_ID));

    expect(heard.message).toEqual([]);
    expect(heard.refusal).toEqual([]);
  });

  it("holds a command sent while disconnected until the next hello", () => {
    const { client, server, scheduler } = setup();
    server.accept().drop(1006);

    void client.send(ROLL, TURN);
    scheduler.runNext();
    const connection = server.accept();

    expect(connection.sent.map((frame) => frame.type)).toEqual(["hello", "roll"]);
  });

  it("resends every unanswered command after a reconnect, with the same ids, in order", async () => {
    const { client, server, scheduler } = setup();
    const first = server.accept();
    const answered = client.send(ROLL, TURN);
    void client.send({ type: "offer_double" }, TURN);
    void client.send({ type: "ready" }, toTurnId(9));
    first.deliver(ackFrame(FIRST_ID));
    await expect(answered).resolves.toMatchObject({ kind: "applied" });

    first.drop(1012);
    scheduler.runNext();
    const second = server.accept();

    expect(second.sent).toEqual([
      { type: "hello", protocol_version: 2, last_seq: 0 },
      { type: "offer_double", cmd_id: SECOND_ID, turn_id: 6 },
      {
        type: "ready",
        cmd_id: "01a2a7ec-2202-7000-8000-000000000000",
        turn_id: 9,
      },
    ]);
  });

  it("keeps unanswered commands across an abort, and resends them on the next connect", () => {
    const { client, server, controller } = setup();
    server.accept();
    void client.send(ROLL, TURN);

    controller.abort();
    client.connect(new AbortController().signal);
    const connection = server.accept();

    expect(connection.sentOfType("roll")).toEqual([
      { type: "roll", cmd_id: FIRST_ID, turn_id: 6 },
    ]);
  });
});
