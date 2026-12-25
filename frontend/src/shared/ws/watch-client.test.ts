import { describe, expect, expectTypeOf, it } from "vitest";

import { welcomeFrame } from "../../test/arena-fixtures";
import { FakeSocketServer } from "../../test/fake-socket";
import { ManualScheduler } from "../../test/manual-scheduler";
import {
  decisionFrame,
  errorFrame,
  eventFrame,
  presenceFrame,
  snapshotFrame,
} from "../../test/protocol-frames";
import { WatchClient, type WatchClientEvents } from "./watch-client";

const URL = "ws://localhost:3000/ws/matches/m-1";

interface Setup {
  readonly client: WatchClient;
  readonly server: FakeSocketServer;
  readonly scheduler: ManualScheduler;
  readonly controller: AbortController;
  readonly heard: { [K in keyof WatchClientEvents]: WatchClientEvents[K][] };
  readonly renewals: { count: number };
  readonly setLastSeq: (seq: number) => void;
}

function setup(): Setup {
  const server = new FakeSocketServer();
  const scheduler = new ManualScheduler();
  const renewals = { count: 0 };
  let lastSeq = 0;
  const client = new WatchClient({
    url: URL,
    socketFactory: server.factory,
    scheduler,
    lastSeq: () => lastSeq,
    renewSession: () => {
      renewals.count += 1;
      return Promise.resolve();
    },
    random: () => 0,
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
  client.connect(controller.signal);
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

describe("WatchClient", () => {
  it("says hello with the last applied seq, and nothing else, on every connection", () => {
    const { server, setLastSeq, scheduler, heard } = setup();
    setLastSeq(4);
    const first = server.accept();
    first.deliver(welcomeFrame());
    first.deliver(eventFrame("event-dice-rolled", 5));
    first.deliver(presenceFrame("online", "online"));
    setLastSeq(5);
    first.drop(1006);
    scheduler.runNext();
    const second = server.accept();

    expect(first.sent).toEqual([{ type: "hello", protocol_version: 2, last_seq: 4 }]);
    expect(second.sent).toEqual([{ type: "hello", protocol_version: 2, last_seq: 5 }]);
    expect(heard.opened).toEqual([{ reconnect: false }, { reconnect: true }]);
  });

  it("emits the welcome, snapshots, events and the presence, mapped", () => {
    const { server, heard } = setup();
    const connection = server.accept();

    connection.deliver(welcomeFrame());
    connection.deliver(snapshotFrame(7));
    connection.deliver(eventFrame("event-dice-rolled", 8));
    connection.deliver(presenceFrame("online", "offline"));

    expect(heard.message.map((message) => message.type)).toEqual([
      "welcome",
      "snapshot",
      "event",
      "presence",
    ]);
    expect(heard.message[0]).toMatchObject({
      type: "welcome",
      perspective: "white",
      seats: {
        white: {
          id: "bot-claude-opus-5-5",
          displayName: "Claude Opus 5.5",
          kind: "bot",
        },
        black: { id: "bot-td-1ply", displayName: "TD 1-ply", kind: "bot" },
      },
    });
    expect(heard.message[3]).toEqual({
      type: "presence",
      presence: { white: "online", black: "offline" },
    });
  });

  it("reports an error frame as a refusal, not as a message", () => {
    const { server, heard } = setup();
    const connection = server.accept();

    connection.deliver(
      errorFrame(null, "FORBIDDEN", "a watcher only follows the match"),
    );

    expect(heard.message).toEqual([]);
    expect(heard.refusal).toEqual([
      { cmdId: null, code: "FORBIDDEN", message: "a watcher only follows the match" },
    ]);
  });

  it.each([
    {
      what: "a decision, which a watcher is never asked for",
      frame: () => decisionFrame("decision-turn", 1),
    },
    {
      what: "an acknowledgement, which a watcher never earns",
      frame: () => ({ type: "ack", cmd_id: "x", duplicate: false }),
    },
  ])("refuses $what as an unreadable frame", ({ frame }) => {
    const { server, heard } = setup();
    const connection = server.accept();

    connection.deliver(frame());

    expect(heard.message).toEqual([]);
    expect(heard.invalidFrame).toHaveLength(1);
  });

  it("reports text that is not JSON as an unreadable frame", () => {
    const { server, heard } = setup();
    const connection = server.accept();

    connection.deliverText("not json");

    expect(heard.invalidFrame).toHaveLength(1);
    expect(heard.invalidFrame[0]?.issues[0]?.message).toMatch(/^Invalid JSON/);
  });

  it.each([
    { code: 4403, reason: "forbidden" },
    { code: 4404, reason: "not-found" },
    { code: 4429, reason: "limit-reached" },
    { code: 4426, reason: "outdated" },
  ] as const)(
    "stops for good on $code ($reason), with no reconnection",
    ({ code, reason }) => {
      const { client, server, scheduler } = setup();
      server.accept().drop(code);

      expect(client.store.getState().status).toEqual({ kind: "refused", reason });
      expect(scheduler.pending).toEqual([]);
      expect(server.connections).toHaveLength(1);
    },
  );

  it("starts a new guest session on 4401, then reconnects", async () => {
    const { server, scheduler, renewals } = setup();
    server.accept().drop(4401);
    await Promise.resolve();
    await Promise.resolve();

    expect(renewals.count).toBe(1);
    scheduler.runNext();
    expect(server.connections).toHaveLength(2);
  });

  it("resynchronises with hello when asked, only while a socket is open", () => {
    const { client, server, setLastSeq } = setup();
    expect(client.resync()).toBe(false);
    const connection = server.accept();
    setLastSeq(9);

    expect(client.resync()).toBe(true);

    expect(connection.sent.at(-1)).toEqual({
      type: "hello",
      protocol_version: 2,
      last_seq: 9,
    });
  });

  it("closes the socket with 1000 when its signal aborts", () => {
    const { client, server, controller } = setup();
    const connection = server.accept();

    controller.abort();

    expect(connection.closedByClient?.code).toBe(1000);
    expect(client.store.getState().status).toEqual({ kind: "closed" });
  });

  it("has no way to send a command (TY600)", () => {
    const { client } = setup();

    // At the type level: nothing on the client sends a frame of the page's choosing.
    expectTypeOf(client).not.toHaveProperty("send");
    // At run time: neither does the object.
    expect("send" in client).toBe(false);
  });
});
