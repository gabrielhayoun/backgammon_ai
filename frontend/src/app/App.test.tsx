import { createMemoryHistory } from "@tanstack/react-router";
import { act, cleanup, render, screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import {
  getThemePreset,
  parseThemeOrThrow,
  themeLinkFragment,
  type ThemeV1,
} from "../domain/theme";
import { ladderCatalogue } from "../test/bot-catalogue";
import { buildThemeInput } from "../test/builders/theme";
import { type KeyValueStorage, PREFERENCES_STORAGE_KEY } from "../shared/preferences";
import { commandIdSequence } from "../test/command-ids";
import { FakeSocketServer } from "../test/fake-socket";
import { ManualScheduler } from "../test/manual-scheduler";
import { setPreferredColorScheme } from "../test/match-media";
import { MemoryStorage } from "../test/memory-storage";
import {
  catalogueHandler,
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
  catalogueHandler(ladderCatalogue()),
  guestSessionHandler(),
  startMatchHandler(newMatchSnapshot(1, "m-42")),
  loadMatchHandler(newMatchSnapshot(9, "m-42")),
);

function renderApp(path = "/", storage: KeyValueStorage | null = null) {
  const server = new FakeSocketServer();
  const scheduler = new ManualScheduler();
  const context = createAppContext({
    location: { origin: TEST_ORIGIN, protocol: "http:", host: "localhost:3000" },
    socketFactory: server.factory,
    scheduler,
    random: () => 0,
    createCommandId: commandIdSequence(),
    storage,
  });
  const router = createAppRouter(
    context,
    createMemoryHistory({ initialEntries: [path] }),
  );
  const view = render(<App context={context} router={router} />);
  return { server, scheduler, router, context, view };
}

// The theme root has no role or name, so it is found by its test id (TY740). The page's
// own root comes first in the document; later ones belong to previews and swatches.
function expectThemeApplied(theme: ThemeV1): HTMLElement {
  const root = screen.getAllByTestId("theme-root")[0];
  if (root === undefined) {
    throw new Error("The page has no theme root.");
  }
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
  it("opens the play page at /play, under a link home", async () => {
    renderApp("/play");

    expect(
      await screen.findByRole("heading", { level: 1, name: "Play backgammon" }),
    ).toBeVisible();
    expect(screen.getByRole("link", { name: "Backgammon AI" })).toHaveAttribute(
      "href",
      "/",
    );
    expect(await screen.findByRole("radio", { name: "Random" })).toBeChecked();
    expect(api.calls()).toEqual(["GET /api/v1/bots"]);
  });

  it("wears Classic Tournament when the system is light, Midnight when it is dark", async () => {
    renderApp("/play");
    await screen.findByRole("heading", { level: 1, name: "Play backgammon" });
    const root = expectThemeApplied(getThemePreset("classic-tournament").theme);

    act(() => {
      setPreferredColorScheme("dark");
    });

    expect(expectThemeApplied(getThemePreset("midnight").theme)).toBe(root);
  });

  it("starts a game and opens its room, which loads the match and connects", async () => {
    const { server, router } = renderApp("/play");

    await userEvent.click(
      await screen.findByRole("button", { name: "Start the game" }),
    );

    expect(await roomHeading()).toBeVisible();
    expect(router.state.location.pathname).toBe("/matches/m-42");
    expect(api.calls()).toEqual([
      "GET /api/v1/bots",
      "POST /api/v1/guest-sessions",
      "POST /api/v1/matches",
      "GET /api/v1/matches/m-42",
      // The room needs the catalogue to say which bot comments (BG-69): it takes the one
      // the play page's loader fetched a moment ago, and asks no more (BG-77).
    ]);
    expect(server.last.url).toBe("ws://localhost:3000/ws/matches/m-42");
    act(() => {
      server.accept();
    });
    expect(server.last.sent).toEqual([
      { type: "hello", protocol_version: 2, last_seq: 9 },
    ]);
  });

  it("tells in the room, from the catalogue, that Random does not comment (BG-69)", async () => {
    renderApp("/matches/m-42");
    await roomHeading();

    await userEvent.click(screen.getByRole("tab", { name: "Commentary" }));

    expect(
      await screen.findByText("Random does not comment on its plays."),
    ).toBeVisible();
  });

  it("starts a game against the bot chosen, and finds it chosen again on the play page", async () => {
    const storage = new MemoryStorage();
    const { router } = renderApp("/play", storage);

    await userEvent.click(await screen.findByRole("radio", { name: "TD 0-ply" }));
    await userEvent.click(screen.getByRole("button", { name: "Start the game" }));
    await screen.findByRole("heading", { level: 1, name: /match/ });
    expect(await api.requests[2]?.json()).toMatchObject({ opponent: "bot-td-0ply" });
    await act(async () => {
      await router.navigate({ to: "/play" });
    });

    expect(await screen.findByRole("radio", { name: "TD 0-ply" })).toBeChecked();
    expect(storage.items.get(PREFERENCES_STORAGE_KEY)).toContain("bot-td-0ply");
  });

  it("opens a room from its address, and shows the match's events", async () => {
    const { server } = renderApp("/matches/m-42");

    expect(await roomHeading()).toBeVisible();
    act(() => {
      server.accept().deliver(eventFrame("event-opening-rolled", 10));
    });

    expect(screen.getByRole("group", { name: "Backgammon board" })).toBeVisible();
    expect(screen.getByRole("link", { name: "New game" })).toHaveAttribute(
      "href",
      "/play",
    );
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
      "GET /api/v1/bots",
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
      expect(router.state.location.pathname).toBe("/play");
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
    ).toHaveAttribute("href", "/play");
  });

  it("wears the theme the player chose, whatever the system says", async () => {
    const storage = new MemoryStorage();
    renderApp("/settings", storage);
    await userEvent.click(await screen.findByRole("radio", { name: "Midnight" }));
    cleanup();

    // A new page over the same storage is a reload (BG-42 S002).
    renderApp("/play", storage);
    await screen.findByRole("heading", { level: 1, name: "Play backgammon" });

    expectThemeApplied(getThemePreset("midnight").theme);
  });

  it("falls back to the system's theme when the stored preferences are broken", async () => {
    const storage = new MemoryStorage();
    storage.items.set(PREFERENCES_STORAGE_KEY, "{broken");

    renderApp("/play", storage);
    await screen.findByRole("heading", { level: 1, name: "Play backgammon" });

    expectThemeApplied(getThemePreset("classic-tournament").theme);
  });

  it("opens the settings page from the header", async () => {
    renderApp("/play");

    await userEvent.click(await screen.findByRole("link", { name: "Settings" }));

    expect(
      await screen.findByRole("heading", { level: 1, name: "Settings" }),
    ).toBeVisible();
    expect(screen.getByRole("radio", { name: "Match my system" })).toBeChecked();
  });

  it("re-themes the page in place when a preset is chosen, and stores the choice", async () => {
    const storage = new MemoryStorage();
    renderApp("/settings", storage);
    await screen.findByRole("heading", { level: 1, name: "Settings" });
    const root = expectThemeApplied(getThemePreset("classic-tournament").theme);

    await userEvent.click(screen.getByRole("radio", { name: "High Contrast" }));

    expect(expectThemeApplied(getThemePreset("high-contrast").theme)).toBe(root);
    expect(JSON.parse(storage.items.get(PREFERENCES_STORAGE_KEY) ?? "")).toMatchObject({
      theme: { kind: "preset", id: "high-contrast" },
    });
  });

  it("leads from the settings page to the theme editor", async () => {
    renderApp("/settings", new MemoryStorage());

    await userEvent.click(
      await screen.findByRole("link", { name: "Design your own theme" }),
    );

    expect(
      await screen.findByRole("heading", { level: 1, name: "Theme editor" }),
    ).toBeVisible();
    expect(screen.getByRole("textbox", { name: "Theme name" })).toHaveValue(
      "Classic Tournament (custom)",
    );
  });

  it("applies a theme saved in the editor everywhere, and keeps it for the next visit", async () => {
    const storage = new MemoryStorage();
    renderApp("/settings/theme", storage);
    const surface = await screen.findByRole("textbox", { name: "Panel surface" });
    await userEvent.clear(surface);
    await userEvent.type(surface, "#123456");
    const root = screen.getAllByTestId("theme-root")[0];
    expect(root?.style.getPropertyValue("--theme-ui-surface")).toBe(
      getThemePreset("classic-tournament").theme.ui.surface,
    );

    await userEvent.click(screen.getByRole("button", { name: "Save theme" }));

    expect(root?.style.getPropertyValue("--theme-ui-surface")).toBe("#123456");
    expect(JSON.parse(storage.items.get(PREFERENCES_STORAGE_KEY) ?? "")).toMatchObject({
      theme: { kind: "custom" },
      customTheme: { name: "Classic Tournament (custom)", ui: { surface: "#123456" } },
    });
    cleanup();

    // A new page over the same storage is a reload.
    renderApp("/settings", storage);
    await screen.findByRole("heading", { level: 1, name: "Settings" });
    expect(
      screen
        .getAllByTestId("theme-root")[0]
        ?.style.getPropertyValue("--theme-ui-surface"),
    ).toBe("#123456");
    expect(
      screen.getByRole("radio", { name: "Your theme: Classic Tournament (custom)" }),
    ).toBeChecked();
  });

  it("opens the editor on the theme a link carries", async () => {
    const theme = parseThemeOrThrow(
      { ...buildThemeInput(), name: "From a friend" },
      "the shared theme",
    );

    renderApp(`/settings/theme${themeLinkFragment(theme)}`, new MemoryStorage());

    expect(await screen.findByRole("textbox", { name: "Theme name" })).toHaveValue(
      "From a friend",
    );
    expect(screen.getByText(/Opened “From a friend” from a link\./)).toBeVisible();
  });

  it("says why a link that is wrong was refused", async () => {
    renderApp("/settings/theme#theme=v1.%21%21", new MemoryStorage());

    expect(await screen.findByRole("alert")).toHaveTextContent("is not base64url text");
    expect(screen.getByRole("textbox", { name: "Theme name" })).toHaveValue(
      "Classic Tournament (custom)",
    );
  });

  it("needs no request to change a setting", async () => {
    renderApp("/settings", new MemoryStorage());
    await screen.findByRole("heading", { level: 1, name: "Settings" });

    await userEvent.click(screen.getByRole("radio", { name: "Nordic Minimal" }));

    expect(api.calls()).toEqual([]);
  });
});
