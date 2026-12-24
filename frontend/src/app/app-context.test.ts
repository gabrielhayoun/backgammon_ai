import { describe, expect, it } from "vitest";

import { browserScheduler } from "../shared/ws";
import { FakeSocketServer } from "../test/fake-socket";
import { ManualScheduler } from "../test/manual-scheduler";
import { TEST_ORIGIN } from "../test/mock-api";
import { newMatchSnapshot } from "../test/protocol-frames";
import { toMatchSnapshot } from "../shared/match";
import { browserPlatform, createAppContext } from "./app-context";

describe("browserPlatform", () => {
  it("is the page's location, the browser's sockets and the browser's timers", () => {
    const platform = browserPlatform();

    expect(platform.location).toBe(window.location);
    expect(platform.scheduler).toBe(browserScheduler);
    expect(typeof platform.socketFactory).toBe("function");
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
});
