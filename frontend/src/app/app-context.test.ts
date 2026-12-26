import { describe, expect, it } from "vitest";

import { PREFERENCES_STORAGE_KEY } from "../shared/preferences";
import { browserScheduler } from "../shared/ws";
import { FakeSocketServer } from "../test/fake-socket";
import { ManualScheduler } from "../test/manual-scheduler";
import { TEST_ORIGIN } from "../test/mock-api";
import { botMatchSnapshot, welcomeFrame } from "../test/arena-fixtures";
import { eventFrame, GUEST_ALICE, newMatchSnapshot } from "../test/protocol-frames";
import { toMatchId } from "../shared/api";
import { toMatchSnapshot, toUser } from "../shared/match";
import { browserPlatform, createAppContext } from "./app-context";

describe("browserPlatform", () => {
  it("is the page's location, the browser's sockets and the browser's timers", () => {
    const platform = browserPlatform();

    expect(platform.location).toBe(window.location);
    expect(platform.scheduler).toBe(browserScheduler);
    expect(typeof platform.socketFactory).toBe("function");
  });

  it("keeps preferences in localStorage, and reads the reduced-motion setting (BG-28)", () => {
    const platform = browserPlatform();

    expect(platform.storage).toBe(window.localStorage);
    expect(platform.prefersReducedMotion?.()).toBe(false);
    // jsdom has no Web Audio: the sounds stay silent.
    expect(platform.createAudioContext?.()).toBeNull();
  });
});

describe("createAppContext", () => {
  it("binds the API client to the page's origin, and opens sockets on its host", () => {
    const server = new FakeSocketServer();
    const context = createAppContext({
      location: { origin: TEST_ORIGIN, protocol: "http:", host: "localhost:3000" },
      socketFactory: server.factory,
      scheduler: new ManualScheduler(),
    });

    const session = context.games.open(toMatchSnapshot(newMatchSnapshot(1, "m-7")));
    session.connect(new AbortController().signal);

    expect(context.api.getConfig().baseUrl).toBe(TEST_ORIGIN);
    expect(server.last.url).toBe("ws://localhost:3000/ws/matches/m-7");
  });

  it("builds the preferences from storage, and animation queues that skip the user's plays (BG-28)", () => {
    const server = new FakeSocketServer();
    const scheduler = new ManualScheduler();
    const stored = new Map([
      [
        PREFERENCES_STORAGE_KEY,
        JSON.stringify({
          version: 1,
          theme: { kind: "system" },
          customTheme: null,
          speed: "slow",
          sound: false,
        }),
      ],
    ]);
    const context = createAppContext({
      location: { origin: TEST_ORIGIN, protocol: "http:", host: "localhost:3000" },
      socketFactory: server.factory,
      scheduler,
      storage: {
        getItem: (key) => stored.get(key) ?? null,
        setItem: (key, value) => {
          stored.set(key, value);
        },
      },
    });
    const session = context.games.open(toMatchSnapshot(newMatchSnapshot(8, "m-8")));
    const queue = context.animate(session, toUser(GUEST_ALICE));
    queue.run(new AbortController().signal);
    session.connect(new AbortController().signal);
    server.accept();

    // Alice plays White: her play is on the board already.
    server.last.deliver(eventFrame("event-play-made", 9));

    expect(context.preferences.store.getState()).toMatchObject({
      speed: "slow",
      sound: false,
    });
    expect(queue.store.getState().step).toBeNull();
    expect(scheduler.pending).toEqual([]);
  });

  it("opens watcher sessions on the match's socket, and draws every play of a watched match (BG-71)", () => {
    const server = new FakeSocketServer();
    const scheduler = new ManualScheduler();
    const context = createAppContext({
      location: { origin: TEST_ORIGIN, protocol: "http:", host: "localhost:3000" },
      socketFactory: server.factory,
      scheduler,
    });
    const session = context.watch(toMatchId("m-01a2a7ee"));
    session.load(toMatchSnapshot(botMatchSnapshot(8)));
    const queue = context.animate(session, null);
    queue.run(new AbortController().signal);
    session.connect(new AbortController().signal);
    server.accept();

    server.last.deliver(welcomeFrame());
    server.last.deliver(eventFrame("event-dice-rolled", 9));

    expect(server.last.url).toBe("ws://localhost:3000/ws/matches/m-01a2a7ee");
    expect(server.last.sent).toEqual([
      { type: "hello", protocol_version: 2, last_seq: 8 },
    ]);
    // Nobody here plays a side, so every event is animated, step by step.
    expect(queue.store.getState().step).not.toBeNull();
  });

  it("starts a new guest session when a watcher's socket says it expired", () => {
    const server = new FakeSocketServer();
    const context = createAppContext({
      location: { origin: TEST_ORIGIN, protocol: "http:", host: "localhost:3000" },
      socketFactory: server.factory,
      scheduler: new ManualScheduler(),
    });
    const session = context.watch(toMatchId("m-01a2a7ee"));
    session.connect(new AbortController().signal);

    server.accept().drop(4401);

    expect(session.connection.getState().status).toEqual({ kind: "renewing-session" });
  });
});
