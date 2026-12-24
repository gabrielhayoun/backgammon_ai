import { createMemoryHistory } from "@tanstack/react-router";
import { act, render, screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { getThemePreset, type ThemeV1 } from "../domain/theme";
import { commandIdSequence } from "../test/command-ids";
import { FakeSocketServer } from "../test/fake-socket";
import { ManualScheduler } from "../test/manual-scheduler";
import { setPreferredColorScheme } from "../test/match-media";
import {
  guestSessionHandler,
  loadMatchHandler,
  networkErrorHandler,
  refusalHandler,
  setupMockApi,
  startMatchHandler,
  TEST_ORIGIN,
} from "../test/mock-api";
import { eventFrame, newMatchSnapshot } from "../test/protocol-frames";
import { App } from "./App";
import { createAppContext } from "./app-context";
import { createAppRouter } from "./router";

const api = setupMockApi(
  guestSessionHandler(),
  startMatchHandler(newMatchSnapshot(1, "m-42")),
  loadMatchHandler(newMatchSnapshot(9, "m-42")),
);

function renderApp(path = "/") {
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
  return { server, scheduler, router };
}

// The theme root has no role or name, so it is found by its test id (TY740).
function expectThemeApplied(theme: ThemeV1): HTMLElement {
  const root = screen.getByTestId("theme-root");
  expect(root.style.getPropertyValue("--theme-ui-surface")).toBe(theme.ui.surface);
  return root;
}

async function roomHeading() {
  return screen.findByRole("heading", {
    level: 1,
    name: "5-point match: Alice (White) against Random (Black)",
  });
}

describe("App", () => {
  it("opens on the play page, under a link home", async () => {
    renderApp("/");

    expect(
      await screen.findByRole("heading", { level: 1, name: "Play backgammon" }),
    ).toBeVisible();
    expect(screen.getByRole("link", { name: "Backgammon AI" })).toHaveAttribute(
      "href",
      "/",
    );
    expect(api.calls()).toEqual([]);
  });

  it("wears Classic Tournament when the system is light, Midnight when it is dark", async () => {
    renderApp("/");
    await screen.findByRole("heading", { level: 1, name: "Play backgammon" });
    const root = expectThemeApplied(getThemePreset("classic-tournament").theme);

    act(() => {
      setPreferredColorScheme("dark");
    });

    expect(expectThemeApplied(getThemePreset("midnight").theme)).toBe(root);
  });

  it("starts a game and opens its room, which loads the match and connects", async () => {
    const { server, router } = renderApp("/");

    await userEvent.click(
      await screen.findByRole("button", { name: "Start the game" }),
    );

    expect(await roomHeading()).toBeVisible();
    expect(router.state.location.pathname).toBe("/matches/m-42");
    expect(api.calls()).toEqual([
      "POST /api/v1/guest-sessions",
      "POST /api/v1/matches",
      "GET /api/v1/matches/m-42",
    ]);
    expect(server.last.url).toBe("ws://localhost:3000/ws/matches/m-42");
    act(() => {
      server.accept();
    });
    expect(server.last.sent).toEqual([
      { type: "hello", protocol_version: 1, last_seq: 9 },
    ]);
  });

  it("opens a room from its address, and shows the match's events", async () => {
    const { server } = renderApp("/matches/m-42");

    expect(await roomHeading()).toBeVisible();
    act(() => {
      server.accept().deliver(eventFrame("event-opening-rolled", 10));
    });

    expect(screen.getByRole("group", { name: "Backgammon board" })).toBeVisible();
    expect(screen.getByRole("link", { name: "New game" })).toHaveAttribute("href", "/");
  });

  it("renews the guest session when the socket says it expired", async () => {
    const { server, scheduler } = renderApp("/matches/m-42");
    await roomHeading();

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

    expect(api.calls()).toEqual([
      "POST /api/v1/guest-sessions",
      "GET /api/v1/matches/m-42",
      "POST /api/v1/guest-sessions",
    ]);
    expect(server.connections).toHaveLength(2);
  });

  it.each([
    {
      status: 404,
      code: "NOT_FOUND",
      title: "No such match",
      text: "It may have ended, or the server restarted.",
    },
    {
      status: 403,
      code: "FORBIDDEN",
      title: "Not your match",
      text: "Only the match's players can open its room.",
    },
  ] as const)(
    "explains a refused room ($code), with a way back",
    async ({ status, code, title, text }) => {
      api.server.use(refusalHandler("get", "/api/v1/matches/:matchId", status, code));
      const { router } = renderApp("/matches/m-42");

      expect(
        await screen.findByRole("heading", { level: 1, name: title }),
      ).toBeVisible();
      expect(screen.getByText(text)).toBeVisible();
      await userEvent.click(screen.getByRole("link", { name: "Start a new game" }));
      expect(router.state.location.pathname).toBe("/");
    },
  );

  it("offers to try again when the server cannot be reached", async () => {
    api.server.use(networkErrorHandler("get", "/api/v1/matches/:matchId"));
    renderApp("/matches/m-42");

    const retry = await screen.findByRole("button", { name: "Try again" });
    expect(
      screen.getByRole("heading", { level: 1, name: "The match could not be loaded" }),
    ).toBeVisible();
    api.server.resetHandlers();
    await userEvent.click(retry);

    expect(await roomHeading()).toBeVisible();
  });

  it("refuses an address that names no match, without asking the server", async () => {
    renderApp("/matches/has%20space");

    expect(
      await screen.findByRole("heading", { level: 1, name: "No such match" }),
    ).toBeVisible();
    expect(screen.getByText("This address does not name a match.")).toBeVisible();
    expect(api.calls()).toEqual([]);
  });

  it("says when a page does not exist", async () => {
    renderApp("/nowhere");

    const notFound = await screen.findByRole("heading", {
      level: 1,
      name: "Page not found",
    });
    expect(notFound).toBeVisible();
    expect(
      within(screen.getByRole("main")).getByRole("link", { name: "Start a new game" }),
    ).toHaveAttribute("href", "/");
  });
});
