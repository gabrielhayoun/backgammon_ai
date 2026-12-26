import { screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { axeViolations } from "../../test/axe";
import { claudeCatalogue, ladderCatalogue } from "../../test/bot-catalogue";
import {
  catalogueHandler,
  networkErrorHandler,
  setupMockApi,
} from "../../test/mock-api";
import { renderWithProviders } from "../../test/render-app";
import { LeaderboardPage } from "./LeaderboardPage";

const api = setupMockApi(catalogueHandler(claudeCatalogue()));

function renderLeaderboard() {
  return renderWithProviders(
    <LeaderboardPage arenaLink={(content) => <a href="/arena">{content}</a>} />,
  );
}

async function renderLoaded() {
  const view = renderLeaderboard();
  await screen.findByRole("table");
  return view;
}

/** The cells of the table's row `index`, the header row being row 0. */
function cellsOf(index: number): HTMLElement[] {
  const row = within(screen.getByRole("table")).getAllByRole("row")[index];
  if (row === undefined) {
    throw new Error(`The table has no row ${String(index)}.`);
  }
  return within(row).getAllByRole("cell");
}

/** The bots' names in the order of the table's rows. */
function order(): string[] {
  return within(screen.getByRole("table"))
    .getAllByRole("row")
    .slice(1)
    .map((row) => within(row).getByRole("rowheader").textContent);
}

const header = (name: RegExp | string) => screen.getByRole("columnheader", { name });

describe("LeaderboardPage", () => {
  it("ranks the bots by rating, the best first, with the unrated last", async () => {
    await renderLoaded();

    expect(
      screen.getByRole("heading", { level: 1, name: "Leaderboard" }),
    ).toBeVisible();
    expect(order()).toEqual([
      "TD 0-ply",
      "Heuristic",
      "Random",
      "TD 1-ply",
      "Claude Haiku 5.5",
      "Claude Sonnet 5.5",
      "Claude Opus 5.5",
    ]);
    expect(cellsOf(1).map((cell) => cell.textContent)).toEqual([
      "1",
      "1620",
      "300 (240 won)",
      "+0.19 (95% range +0.12 to +0.26)",
    ]);
    expect(cellsOf(3)[3]).toHaveTextContent(
      "\u22120.80 (95% range \u22120.90 to \u22120.70)",
    );
  });

  it("says what a bot without a rating, or without a measure against PubEval, has", async () => {
    await renderLoaded();

    const unrated = cellsOf(4);
    expect(unrated.map((cell) => cell.textContent)).toEqual([
      "\u2014",
      "Not rated",
      "\u2014",
      "Not measured",
    ]);
  });

  it("says how the numbers are made, with the report's date", async () => {
    await renderLoaded();

    expect(screen.getByText("Ratings report of 2026-12-25.")).toBeVisible();
    expect(
      screen.getByText(/Ratings compare these bots with each other only/),
    ).toHaveTextContent(
      /5-point matches played with the doubling cube, every bot starting at 1500\. The run of 2026-12-25 rated 1500 matches, 100 for each pair/,
    );
    expect(
      screen.getByText(/single money games without the doubling cube/),
    ).toHaveTextContent(/same dice for both sides.*95% interval.*up to 1000 games/);
    expect(screen.getByText(/did not play in the report's run/)).toBeVisible();
    expect(screen.getByText(/Only bots are ranked/)).toBeVisible();
    expect(screen.getByRole("link", { name: "the arena" })).toHaveAttribute(
      "href",
      "/arena",
    );
  });

  it("draws one interval bar for each bot measured against PubEval, hidden from screen readers", async () => {
    const { container } = await renderLoaded();

    const bars = container.querySelectorAll('[aria-hidden="true"].relative');
    expect(bars).toHaveLength(3);
  });

  it("sorts by pointer: a click sorts a column, and a second click flips it", async () => {
    await renderLoaded();
    expect(header(/^Rating/)).toHaveAttribute("aria-sort", "descending");

    await userEvent.click(screen.getByRole("button", { name: /^Bot/ }));
    expect(order().slice(0, 3)).toEqual([
      "Claude Haiku 5.5",
      "Claude Opus 5.5",
      "Claude Sonnet 5.5",
    ]);
    expect(header(/^Bot/)).toHaveAttribute("aria-sort", "ascending");
    expect(header(/^Rating/)).not.toHaveAttribute("aria-sort");

    await userEvent.click(screen.getByRole("button", { name: /^Bot/ }));
    expect(header(/^Bot/)).toHaveAttribute("aria-sort", "descending");
    expect(order()[0]).toBe("TD 1-ply");
  });

  it("sorts by keyboard alone, and announces the new order", async () => {
    await renderLoaded();

    // The arena link and the scrolling region come first, then the headers in order.
    for (let presses = 0; presses < 8; presses += 1) {
      if (
        document.activeElement ===
        screen.getByRole("button", { name: /^Rated matches/ })
      ) {
        break;
      }
      await userEvent.tab();
    }
    expect(screen.getByRole("button", { name: /^Rated matches/ })).toHaveFocus();
    await userEvent.keyboard("{Enter}");

    expect(order().slice(0, 3)).toEqual(["Random", "Heuristic", "TD 0-ply"]);
    expect(screen.getByRole("status")).toHaveTextContent(
      "Sorted by Rated matches, most first.",
    );
    await userEvent.keyboard(" ");
    expect(screen.getByRole("status")).toHaveTextContent(
      "Sorted by Rated matches, fewest first.",
    );
  });

  it("does not change a bot's rank when the table is sorted", async () => {
    await renderLoaded();

    await userEvent.click(screen.getByRole("button", { name: /^Bot/ }));

    expect(cellsOf(order().indexOf("Random") + 1)[0]).toHaveTextContent("3");
  });

  it("scrolls inside a focusable region, so a phone reads the table without zooming", async () => {
    await renderLoaded();

    const region = screen.getByRole("region", { name: "The bots, ranked by rating" });
    expect(region).toHaveAttribute("tabindex", "0");
    expect(within(region).getByRole("table")).toBeVisible();
  });

  it("marks a bot that cannot play now", async () => {
    const wire = ladderCatalogue();
    api.server.use(
      catalogueHandler({
        ...wire,
        bots: wire.bots.map((bot) =>
          bot.id === "bot-td-1ply" ? { ...bot, available: false } : bot,
        ),
      }),
    );
    renderLeaderboard();

    expect(await screen.findByText("Not available right now")).toBeVisible();
  });

  it("says that nothing is rated when the server has no report", async () => {
    const wire = ladderCatalogue();
    api.server.use(
      catalogueHandler({
        ...wire,
        ratings_run: null,
        bots: wire.bots.map((bot) => ({ ...bot, rating: null })),
      }),
    );
    renderLeaderboard();

    expect(await screen.findByText(/No ratings report is available yet/)).toBeVisible();
    expect(screen.queryByText(/Ratings report of/)).toBeNull();
    expect(screen.getAllByText("Not rated")).toHaveLength(4);
    expect(screen.queryByText(/did not play in the report/)).toBeNull();
  });

  it("shows a status while the ratings load", () => {
    renderLeaderboard();

    expect(screen.getByRole("status")).toHaveTextContent("Loading the ratings…");
  });

  it("says why the ratings could not load, and loads them on Try again", async () => {
    api.server.use(networkErrorHandler("get", "/api/v1/bots"));
    renderLeaderboard();

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The ratings could not be loaded.");

    api.server.use(catalogueHandler(ladderCatalogue()));
    await userEvent.click(within(alert).getByRole("button", { name: "Try again" }));

    expect(await screen.findByRole("table")).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("has no axe violations, loaded", async () => {
    const { container } = await renderLoaded();

    expect(await axeViolations(container)).toEqual([]);
  });

  it("has no axe violations while loading and after a failure", async () => {
    const loading = renderLeaderboard();
    expect(await axeViolations(loading.container)).toEqual([]);
    loading.unmount();

    api.server.use(networkErrorHandler("get", "/api/v1/bots"));
    const failed = renderLeaderboard();
    await screen.findByRole("alert");
    expect(await axeViolations(failed.container)).toEqual([]);
  });
});
