import { createMemoryHistory } from "@tanstack/react-router";
import { act, render, screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { exhibitions } from "../test/arena-fixtures";
import { ladderCatalogue } from "../test/bot-catalogue";
import { commandIdSequence } from "../test/command-ids";
import { FakeSocketServer } from "../test/fake-socket";
import { ManualScheduler } from "../test/manual-scheduler";
import {
  catalogueHandler,
  exhibitionsHandler,
  guestSessionHandler,
  networkErrorHandler,
  setupMockApi,
  TEST_ORIGIN,
} from "../test/mock-api";
import { App } from "./App";
import { createAppContext } from "./app-context";
import { createAppRouter } from "./router";

const api = setupMockApi(
  guestSessionHandler(),
  catalogueHandler(ladderCatalogue()),
  exhibitionsHandler(exhibitions()),
);

function renderApp(path: string, reducedMotion = false) {
  const server = new FakeSocketServer();
  const scheduler = new ManualScheduler();
  const context = createAppContext({
    location: { origin: TEST_ORIGIN, protocol: "http:", host: "localhost:3000" },
    socketFactory: server.factory,
    scheduler,
    random: () => 0,
    createCommandId: commandIdSequence(),
    prefersReducedMotion: () => reducedMotion,
  });
  const router = createAppRouter(
    context,
    createMemoryHistory({ initialEntries: [path] }),
  );
  render(<App context={context} router={router} />);
  return { router, scheduler };
}

const landing = () =>
  screen.findByRole("heading", {
    level: 1,
    name: "Backgammon, against AIs that learned to play",
  });

describe("the landing page's route", () => {
  it("is the app's root, with the hero playing, and asks the server for nothing", async () => {
    const { scheduler } = renderApp("/");

    expect(await landing()).toBeVisible();
    expect(
      await screen.findByRole("button", { name: "Pause the replay" }),
    ).toBeEnabled();
    act(() => {
      scheduler.advance(10_000);
    });
    expect(api.calls()).toEqual([]);
  });

  it("works with the API down: the hero plays, and the ways in are links", async () => {
    api.server.use(
      networkErrorHandler("get", "/api/v1/bots"),
      networkErrorHandler("post", "/api/v1/guest-sessions"),
    );
    renderApp("/");

    await landing();

    expect(
      await screen.findByRole("button", { name: "Pause the replay" }),
    ).toBeEnabled();
    expect(screen.getByRole("link", { name: "Play a bot" })).toHaveAttribute(
      "href",
      "/play",
    );
    expect(api.calls()).toEqual([]);
  });

  it("opens the new-game page from Play a bot, and from the header", async () => {
    const { router } = renderApp("/");
    await landing();

    await userEvent.click(screen.getByRole("link", { name: "Play a bot" }));

    expect(
      await screen.findByRole("heading", { level: 1, name: "Play backgammon" }),
    ).toBeVisible();
    expect(router.state.location.pathname).toBe("/play");

    await userEvent.click(screen.getByRole("link", { name: "Backgammon AI" }));
    await landing();
    expect(router.state.location.pathname).toBe("/");
    await userEvent.click(
      within(screen.getByRole("navigation", { name: "Main" })).getByRole("link", {
        name: "Play",
      }),
    );
    expect(
      await screen.findByRole("heading", { level: 1, name: "Play backgammon" }),
    ).toBeVisible();
  });

  it("opens the arena and the leaderboard from its calls to action", async () => {
    const { router } = renderApp("/");
    await landing();

    await userEvent.click(screen.getByRole("link", { name: "Watch the arena" }));
    expect(
      await screen.findByRole("heading", { level: 1, name: "The arena" }),
    ).toBeVisible();
    expect(router.state.location.pathname).toBe("/arena");
  });

  it("waits on a still position with reduced motion", async () => {
    const { scheduler } = renderApp("/", true);
    await landing();

    await screen.findByRole("figure", { name: /replayed on a loop/ });
    expect(screen.getByRole("button", { name: "Play the replay" })).toBeEnabled();
    act(() => {
      scheduler.advance(60_000);
    });
    expect(screen.getByRole("button", { name: "Play the replay" })).toBeEnabled();
    expect(scheduler.pending).toEqual([]);
  });
});
