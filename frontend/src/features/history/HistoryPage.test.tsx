import { screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { axeViolations } from "../../test/axe";
import {
  guestSessionHandler,
  historyHandler,
  networkErrorHandler,
  setupMockApi,
} from "../../test/mock-api";
import { renderWithProviders } from "../../test/render-app";
import { HISTORY_PAGE, historyPages } from "../../test/replay-fixtures";
import { type HistoryLinks, HistoryPage } from "./HistoryPage";

// The app builds these with the router's `Link`; the page only asks for them.
const LINKS: HistoryLinks = {
  replay: ({ matchId, label }, content) => (
    <a href={`/matches/${matchId}/replay`} aria-label={label}>
      {content}
    </a>
  ),
  room: ({ matchId, label }, content) => (
    <a href={`/matches/${matchId}`} aria-label={label}>
      {content}
    </a>
  ),
  play: (content) => <a href="/">{content}</a>,
};

const api = setupMockApi(
  guestSessionHandler(),
  historyHandler(historyPages(HISTORY_PAGE.matches, 20)),
);

function renderHistory() {
  return renderWithProviders(
    <main>
      <HistoryPage links={LINKS} />
    </main>,
  );
}

function rowAt(items: readonly HTMLElement[], index: number): HTMLElement {
  const item = items[index];
  if (item === undefined) {
    throw new Error(`The list has no row ${String(index)}.`);
  }
  return item;
}

async function rows() {
  const list = await screen.findByRole("list", { name: "Your matches" });
  return within(list).getAllByRole("listitem");
}

describe("HistoryPage", () => {
  it("lists the guest's matches, newest first, with how each stands or ended", async () => {
    renderHistory();

    const items = await rows();

    expect(items).toHaveLength(3);
    expect(
      within(rowAt(items, 0)).getByText("3-point match in hot-seat"),
    ).toBeVisible();
    expect(
      within(rowAt(items, 0)).getByText("In progress, White 1, Black 0"),
    ).toBeVisible();
    expect(
      within(rowAt(items, 1)).getByText("3-point match against Random"),
    ).toBeVisible();
    expect(within(rowAt(items, 1)).getByText("Won 3 to 1")).toBeVisible();
    expect(
      within(rowAt(items, 2)).getByText("5-point match against Random"),
    ).toBeVisible();
    expect(within(rowAt(items, 2)).getByText("Lost 0 to 5")).toBeVisible();
  });

  it("gives each match its start as a time element", async () => {
    renderHistory();

    const items = await rows();

    const started = items.map((item) =>
      within(item)
        .getByText(/^\d\d? Dec 2026, \d\d:\d\d$/)
        .getAttribute("datetime"),
    );
    expect(started).toEqual([
      "2026-12-24T14:05:00Z",
      "2026-12-24T13:10:00Z",
      "2026-12-24T12:00:00Z",
    ]);
  });

  it("opens each match's replay, and a match in progress also its game room", async () => {
    renderHistory();

    const items = await rows();

    const replays = items.map((item) =>
      within(item)
        .getByRole("link", { name: /^Replay / })
        .getAttribute("href"),
    );
    expect(replays).toEqual([
      "/matches/m-5d2b9c10/replay",
      "/matches/m-3f6a81e4/replay",
      "/matches/m-01a2a7ec/replay",
    ]);
    expect(
      within(rowAt(items, 0)).getByRole("link", { name: /game room/ }),
    ).toHaveAttribute("href", "/matches/m-5d2b9c10");
    expect(screen.getAllByRole("link", { name: /game room/ })).toHaveLength(1);
  });

  it("names each replay link by its match, so that the rows can be told apart", async () => {
    renderHistory();

    await rows();

    expect(
      screen.getByRole("link", {
        name: /^Replay the 5-point match against Random from 24 Dec 2026, \d\d:\d\d$/,
      }),
    ).toBeVisible();
  });

  it("says that the history belongs to this browser", async () => {
    renderHistory();

    expect(
      await screen.findByRole("heading", { level: 1, name: "Match history" }),
    ).toBeVisible();
    expect(screen.getByText(/history belongs to this browser/)).toHaveTextContent(
      /clearing its cookies, or playing from another browser, starts a new and empty history\./,
    );
  });

  it("shows that the matches are loading, then says how many it shows", async () => {
    renderHistory();

    expect(screen.getByRole("status")).toHaveTextContent("Loading your matches…");
    await rows();

    expect(screen.getByRole("status")).toHaveTextContent(
      "Showing 3 matches. These are all of them.",
    );
    expect(screen.queryByRole("button", { name: "Show older matches" })).toBeNull();
  });

  it("says how to start a match when there is no history yet", async () => {
    api.server.use(
      historyHandler([{ cursor: null, page: { matches: [], next_cursor: null } }]),
    );
    renderHistory();

    expect(await screen.findByText(/You have not played a match yet/)).toBeVisible();
    expect(screen.getByRole("link", { name: "Start a game" })).toHaveAttribute(
      "href",
      "/",
    );
    expect(screen.queryByRole("list", { name: "Your matches" })).toBeNull();
    expect(screen.getByText(/history belongs to this browser/)).toBeVisible();
  });

  it("shows the matches page by page, moving the focus to the first new one", async () => {
    api.server.use(historyHandler(historyPages(HISTORY_PAGE.matches, 2)));
    renderHistory();
    expect(await rows()).toHaveLength(2);
    expect(screen.getByRole("status")).toHaveTextContent("Showing 2 matches.");

    await userEvent.click(screen.getByRole("button", { name: "Show older matches" }));

    expect(await screen.findByText("Lost 0 to 5")).toBeVisible();
    expect(await rows()).toHaveLength(3);
    expect(
      screen.getByRole("link", { name: /^Replay the 5-point match against Random/ }),
    ).toHaveFocus();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Showing 3 matches. These are all of them.",
    );
    expect(screen.queryByRole("button", { name: "Show older matches" })).toBeNull();
    expect(
      api.calls().filter((call) => call === "GET /api/v1/me/matches"),
    ).toHaveLength(2);
  });

  it("says why the history could not load, and tries again", async () => {
    api.server.use(networkErrorHandler("get", "/api/v1/me/matches"));
    renderHistory();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Can't reach the server. Check that it is running, then try again.",
    );
    api.server.use(historyHandler(historyPages(HISTORY_PAGE.matches, 20)));
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));

    expect(await rows()).toHaveLength(3);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("says why an older page could not load, and keeps the matches it has", async () => {
    const [first] = historyPages(HISTORY_PAGE.matches, 2);
    api.server.use(
      http.get("/api/v1/me/matches", ({ request }) =>
        new URL(request.url).searchParams.has("cursor")
          ? HttpResponse.error()
          : HttpResponse.json(first?.page),
      ),
    );
    renderHistory();
    expect(await rows()).toHaveLength(2);

    await userEvent.click(screen.getByRole("button", { name: "Show older matches" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Can't reach the server.",
    );
    expect(await rows()).toHaveLength(2);
    api.server.use(historyHandler(historyPages(HISTORY_PAGE.matches, 2)));
    await userEvent.click(screen.getByRole("button", { name: "Show older matches" }));
    expect(await screen.findByText("Lost 0 to 5")).toBeVisible();
  });

  it("has no accessibility violation", async () => {
    const { container } = renderHistory();
    await rows();

    expect(await axeViolations(container)).toEqual([]);
  });
});
