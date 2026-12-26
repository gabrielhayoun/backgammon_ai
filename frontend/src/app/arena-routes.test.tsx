import { createMemoryHistory } from "@tanstack/react-router";
import { act, render, screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import {
  botMatchSnapshot,
  EXHIBITION_ID,
  exhibition,
  exhibitions,
  finishedExhibition,
  welcomeFrame,
} from "../test/arena-fixtures";
import { claudeCatalogue } from "../test/bot-catalogue";
import { commandIdSequence } from "../test/command-ids";
import { FakeSocketServer } from "../test/fake-socket";
import { ManualScheduler } from "../test/manual-scheduler";
import {
  catalogueHandler,
  exhibitionsHandler,
  guestSessionHandler,
  loadMatchHandler,
  refusalHandler,
  replayHandler,
  setupMockApi,
  startExhibitionHandler,
  TEST_ORIGIN,
} from "../test/mock-api";
import { eventFrame, newMatchSnapshot } from "../test/protocol-frames";
import { FINISHED_REPLAY } from "../test/replay-fixtures";
import { App } from "./App";
import { createAppContext } from "./app-context";
import { createAppRouter } from "./router";

const api = setupMockApi(
  guestSessionHandler(),
  catalogueHandler(claudeCatalogue()),
  exhibitionsHandler(exhibitions(exhibition(), finishedExhibition())),
  startExhibitionHandler(exhibition()),
  loadMatchHandler(botMatchSnapshot(4, EXHIBITION_ID)),
);

function renderApp(path: string) {
  const server = new FakeSocketServer();
  const scheduler = new ManualScheduler();
  const context = createAppContext({
    location: { origin: TEST_ORIGIN, protocol: "http:", host: "localhost:3000" },
    socketFactory: server.factory,
    scheduler,
    random: () => 0,
    createCommandId: commandIdSequence(),
  });
  const router = createAppRouter(
    context,
    createMemoryHistory({ initialEntries: [path] }),
  );
  render(<App context={context} router={router} />);
  return { router, server, scheduler };
}

const WATCH_PATH = `/arena/${EXHIBITION_ID}`;
const nav = () => within(screen.getByRole("navigation", { name: "Main" }));

async function watchHeading() {
  return screen.findByRole("heading", {
    level: 1,
    name: "5-point match: Claude Opus 5.5 (White) against TD 1-ply (Black)",
  });
}

describe("the arena and leaderboard routes", () => {
  it("links the arena and the leaderboard from the header, on every page", async () => {
    const { router } = renderApp("/play");
    await screen.findByRole("heading", { level: 1, name: "Play backgammon" });

    await userEvent.click(nav().getByRole("link", { name: "Arena" }));

    expect(
      await screen.findByRole("heading", { level: 1, name: "The arena" }),
    ).toBeVisible();
    expect(router.state.location.pathname).toBe("/arena");
    await userEvent.click(nav().getByRole("link", { name: "Leaderboard" }));
    expect(
      await screen.findByRole("heading", { level: 1, name: "Leaderboard" }),
    ).toBeVisible();
    expect(router.state.location.pathname).toBe("/leaderboard");
  });

  it("lists the matches, each opening its watch view or its replay", async () => {
    renderApp("/arena");

    const watch = await screen.findByRole("link", { name: /^Watch the 3-point match/ });
    const replay = await screen.findByRole("link", {
      name: /^Replay the 1-point match/,
    });

    expect(watch).toHaveAttribute("href", WATCH_PATH);
    expect(replay).toHaveAttribute("href", "/matches/m-01a2a7ef/replay");
  });

  it("starts a match between two bots as a guest with no session yet, and opens its watch view", async () => {
    const { router } = renderApp("/arena");

    await userEvent.click(
      await screen.findByRole("button", { name: "Start the match" }),
    );

    expect(await watchHeading()).toBeVisible();
    expect(router.state.location.pathname).toBe(WATCH_PATH);
    expect(api.calls()).toContain("POST /api/v1/guest-sessions");
    expect(api.calls()).toContain("POST /api/v1/arena/matches");
    expect(api.calls()).toContain(`GET /api/v1/matches/${EXHIBITION_ID}`);
  });

  it("opens a watch view from its address, loads the match, connects as a watcher and shows its events", async () => {
    const { server } = renderApp(WATCH_PATH);

    expect(await watchHeading()).toBeVisible();
    expect(server.last.url).toBe(`ws://localhost:3000/ws/matches/${EXHIBITION_ID}`);
    act(() => {
      server.accept();
      server.last.deliver(welcomeFrame());
      server.last.deliver(eventFrame("event-opening-rolled", 5));
    });

    expect(server.last.sent).toEqual([
      { type: "hello", protocol_version: 2, last_seq: 4 },
    ]);
    expect(screen.getByRole("group", { name: "Backgammon board" })).toBeVisible();
    expect(screen.getByText(/You are watching this match/)).toBeVisible();
    expect(screen.getByRole("link", { name: "The arena" })).toHaveAttribute(
      "href",
      "/arena",
    );
    expect(screen.queryByRole("link", { name: "New game" })).toBeNull();
  });

  it("opens the replay instead when the match is already over", async () => {
    const over = botMatchSnapshot(9, EXHIBITION_ID);
    api.server.use(
      loadMatchHandler({
        ...over,
        state: { ...over.state, phase: "match_over", winner: "white" },
      }),
      replayHandler({ ...FINISHED_REPLAY, match_id: EXHIBITION_ID }),
    );
    const { router, server } = renderApp(WATCH_PATH);

    expect(await screen.findByRole("status", { name: "Current event" })).toBeVisible();

    expect(router.state.location.pathname).toBe(`/matches/${EXHIBITION_ID}/replay`);
    expect(server.connections).toHaveLength(0);
  });

  it("opens the game room, not a watch view, for a match the guest plays in", async () => {
    api.server.use(loadMatchHandler(newMatchSnapshot(9, "m-42")));
    const { router, server } = renderApp("/arena/m-42");

    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "5-point match: Alice (White) against Random (Black)",
      }),
    ).toBeVisible();

    expect(router.state.location.pathname).toBe("/matches/m-42");
    expect(screen.queryByText(/You are watching this match/)).toBeNull();
    expect(server.last.url).toBe("ws://localhost:3000/ws/matches/m-42");
  });

  it("says plainly that a match that is not an exhibition cannot be watched, with a way back", async () => {
    api.server.use(refusalHandler("get", "/api/v1/matches/:matchId", 403, "FORBIDDEN"));
    const { router, server } = renderApp("/arena/m-42");

    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "This match cannot be watched",
      }),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
    expect(server.connections).toHaveLength(0);
    await userEvent.click(screen.getByRole("link", { name: "Back to the arena" }));
    expect(router.state.location.pathname).toBe("/arena");
  });

  it("offers to try again when the match could not be loaded", async () => {
    api.server.use(
      refusalHandler("get", "/api/v1/matches/:matchId", 500, "INTERNAL_ERROR", {
        once: true,
      }),
    );
    renderApp(WATCH_PATH);

    await userEvent.click(await screen.findByRole("button", { name: "Try again" }));

    expect(await watchHeading()).toBeVisible();
  });

  it("refuses an address that names no match, without asking the server", async () => {
    renderApp("/arena/has space");

    expect(
      await screen.findByRole("heading", { level: 1, name: "No such match" }),
    ).toBeVisible();
    expect(
      api.calls().filter((call) => call.startsWith("GET /api/v1/matches")),
    ).toEqual([]);
  });

  it("starts a new guest session when the watcher's socket says it expired, then reconnects", async () => {
    const { server, scheduler } = renderApp(WATCH_PATH);
    await watchHeading();

    act(() => {
      server.accept().drop(4401);
    });
    await act(async () => {
      await new Promise((resolve) => {
        setTimeout(resolve, 0);
      });
    });
    act(() => {
      scheduler.runNext();
    });

    expect(
      api.calls().filter((call) => call === "POST /api/v1/guest-sessions"),
    ).toHaveLength(2);
    expect(server.connections).toHaveLength(2);
  });
});
