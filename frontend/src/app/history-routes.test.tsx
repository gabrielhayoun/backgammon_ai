import { createMemoryHistory } from "@tanstack/react-router";
import { act, render, screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { commandIdSequence } from "../test/command-ids";
import { FakeSocketServer } from "../test/fake-socket";
import { ManualScheduler } from "../test/manual-scheduler";
import {
  guestSessionHandler,
  historyHandler,
  loadMatchHandler,
  replayHandler,
  setupMockApi,
  TEST_ORIGIN,
} from "../test/mock-api";
import { newMatchSnapshot } from "../test/protocol-frames";
import {
  FINISHED_REPLAY,
  HISTORY_PAGE,
  historyPages,
  RECORDED_MATCH_ID,
  replayInProgress,
} from "../test/replay-fixtures";
import { App } from "./App";
import { createAppContext } from "./app-context";
import { createAppRouter } from "./router";

const api = setupMockApi(
  guestSessionHandler(),
  historyHandler(historyPages(HISTORY_PAGE.matches, 20)),
  replayHandler(FINISHED_REPLAY),
  loadMatchHandler(newMatchSnapshot(9, "m-42")),
);

function renderApp(path: string) {
  const context = createAppContext({
    location: { origin: TEST_ORIGIN, protocol: "http:", host: "localhost:3000" },
    socketFactory: new FakeSocketServer().factory,
    scheduler: new ManualScheduler(),
    random: () => 0,
    createCommandId: commandIdSequence(),
  });
  const router = createAppRouter(
    context,
    createMemoryHistory({ initialEntries: [path] }),
  );
  render(<App context={context} router={router} />);
  return { router };
}

const REPLAY_PATH = `/matches/${RECORDED_MATCH_ID}/replay`;

async function eventLine() {
  return screen.findByRole("status", { name: "Current event" });
}

describe("the replay route's loader (BG-77)", () => {
  it("asks for the replay once: the loader's request is the page's", async () => {
    renderApp(REPLAY_PATH);

    expect(await eventLine()).toBeVisible();

    expect(api.calls().filter((call) => call.includes("/replay"))).toHaveLength(1);
  });
});

describe("the history and replay routes", () => {
  it("opens the history from the link in the header", async () => {
    const { router } = renderApp("/play");
    await screen.findByRole("heading", { level: 1, name: "Play backgammon" });

    await userEvent.click(
      within(screen.getByRole("navigation", { name: "Main" })).getByRole("link", {
        name: "History",
      }),
    );

    expect(
      await screen.findByRole("heading", { level: 1, name: "Match history" }),
    ).toBeVisible();
    expect(router.state.location.pathname).toBe("/history");
    expect(await screen.findAllByRole("link", { name: /^Replay / })).toHaveLength(3);
  });

  it("opens a match's replay from its row, at the first event", async () => {
    const { router } = renderApp("/history");

    await userEvent.click(
      await screen.findByRole("link", { name: /^Replay the 5-point match/ }),
    );

    expect(await eventLine()).toHaveTextContent(
      "Event 1 of 23: The match was created.",
    );
    expect(router.state.location.pathname).toBe(REPLAY_PATH);
    expect(router.state.location.search).toEqual({});
  });

  it("opens a match in progress's game room from its row", async () => {
    const { router } = renderApp("/history");

    await userEvent.click(await screen.findByRole("link", { name: /game room/ }));

    expect(router.state.location.pathname).toBe("/matches/m-5d2b9c10");
  });

  it("opens the event named in the address", async () => {
    renderApp(`${REPLAY_PATH}?frame=12`);

    expect(await eventLine()).toHaveTextContent("Event 12 of 23:");
  });

  it.each([
    { search: "?frame=99", event: "Event 23 of 23:" },
    { search: "?frame=0", event: "Event 1 of 23:" },
    { search: "?frame=twelve", event: "Event 1 of 23:" },
    { search: "?frame=2.5", event: "Event 1 of 23:" },
  ])("opens $event for $search", async ({ search, event }) => {
    renderApp(`${REPLAY_PATH}${search}`);

    expect(await eventLine()).toHaveTextContent(event);
  });

  it("keeps the event in the address, so that a link opens the same moment", async () => {
    const { router } = renderApp(REPLAY_PATH);
    await eventLine();

    await userEvent.click(screen.getByRole("button", { name: "Next turn" }));
    await userEvent.click(screen.getByRole("button", { name: "Next game" }));

    expect(await eventLine()).toHaveTextContent("Event 15 of 23:");
    expect(router.state.location.search).toEqual({ frame: 15 });
    expect(router.state.location.href).toBe(`${REPLAY_PATH}?frame=15`);
  });

  it("replaces the address at each move, so that Back leaves the replay", async () => {
    const { router } = renderApp("/history");
    await userEvent.click(
      await screen.findByRole("link", { name: /^Replay the 5-point match/ }),
    );
    await eventLine();

    await userEvent.click(screen.getByRole("button", { name: "Next event" }));
    await userEvent.click(screen.getByRole("button", { name: "Next event" }));
    await userEvent.click(screen.getByRole("button", { name: "End" }));
    expect(router.state.location.search).toEqual({ frame: 23 });
    act(() => {
      router.history.back();
    });

    expect(
      await screen.findByRole("heading", { level: 1, name: "Match history" }),
    ).toBeVisible();
    expect(router.state.location.pathname).toBe("/history");
  });

  it("links the replay back to the history", async () => {
    const { router } = renderApp(REPLAY_PATH);
    await eventLine();

    await userEvent.click(screen.getByRole("link", { name: "Match history" }));

    expect(
      await screen.findByRole("heading", { level: 1, name: "Match history" }),
    ).toBeVisible();
    expect(router.state.location.pathname).toBe("/history");
  });

  it("links the game room to its replay", async () => {
    const { router } = renderApp("/matches/m-42");

    await userEvent.click(
      await screen.findByRole("link", { name: "Replay this match" }),
    );

    expect(await eventLine()).toBeVisible();
    expect(router.state.location.pathname).toBe("/matches/m-42/replay");
  });

  it("sends a guest with no history to the play page", async () => {
    api.server.use(
      historyHandler([{ cursor: null, page: { matches: [], next_cursor: null } }]),
    );
    const { router } = renderApp("/history");

    await userEvent.click(await screen.findByRole("link", { name: "Start a game" }));

    expect(
      await screen.findByRole("heading", { level: 1, name: "Play backgammon" }),
    ).toBeVisible();
    expect(router.state.location.pathname).toBe("/play");
  });

  it("links the replay of a match in progress to its game room", async () => {
    api.server.use(replayHandler(replayInProgress(9)));
    const { router } = renderApp(REPLAY_PATH);

    await userEvent.click(
      await screen.findByRole("link", { name: "Go to its game room" }),
    );

    expect(
      await screen.findByRole("heading", { level: 1, name: /point match/ }),
    ).toBeVisible();
    expect(router.state.location.pathname).toBe(`/matches/${RECORDED_MATCH_ID}`);
  });

  it("refuses an address that names no match, without asking the server", async () => {
    renderApp("/matches/not%20a%20match/replay");

    expect(await screen.findByRole("heading", { name: "No such match" })).toBeVisible();
    expect(api.calls()).toEqual([]);
  });
});
