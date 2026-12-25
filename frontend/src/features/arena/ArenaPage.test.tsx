import { screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import {
  EXHIBITION_ID,
  exhibition,
  exhibitions,
  finishedExhibition,
} from "../../test/arena-fixtures";
import { axeViolations } from "../../test/axe";
import { claudeCatalogue, ladderCatalogue } from "../../test/bot-catalogue";
import {
  catalogueHandler,
  exhibitionsHandler,
  guestSessionHandler,
  networkErrorHandler,
  refusalHandler,
  setupMockApi,
  startExhibitionHandler,
} from "../../test/mock-api";
import { renderWithProviders } from "../../test/render-app";
import { ArenaPage } from "./ArenaPage";
import type { ArenaLinks } from "./ExhibitionList";

const api = setupMockApi(
  catalogueHandler(claudeCatalogue()),
  guestSessionHandler(),
  exhibitionsHandler(exhibitions()),
  startExhibitionHandler(exhibition()),
);

// The page knows no routes: plain anchors stand for the app's links.
const LINKS: ArenaLinks = {
  watch: ({ matchId, label }, content) => (
    <a href={`/arena/${matchId}`} aria-label={label}>
      {content}
    </a>
  ),
  replay: ({ matchId, label }, content) => (
    <a href={`/matches/${matchId}/replay`} aria-label={label}>
      {content}
    </a>
  ),
};

function renderArena(refreshMs?: number) {
  const onStarted = vi.fn<(matchId: string) => void>();
  const view = renderWithProviders(
    <ArenaPage
      onStarted={onStarted}
      links={LINKS}
      {...(refreshMs === undefined ? {} : { refreshMs })}
    />,
  );
  return { onStarted, view };
}

async function renderLoaded() {
  const page = renderArena();
  await screen.findAllByRole("radio", { name: "Random" });
  return page;
}

const white = () => screen.getByRole("group", { name: "White" });
const black = () => screen.getByRole("group", { name: "Black" });
const startButton = () => screen.getByRole("button", { name: "Start the match" });

function startBody(): Promise<unknown> {
  const post = api.requests.find(
    (request) => request.method === "POST" && request.url.endsWith("/arena/matches"),
  );
  return post === undefined ? Promise.resolve(undefined) : post.json();
}

describe("ArenaPage's list", () => {
  it("lists what plays now with a link to watch it, and what finished with a link to replay it", async () => {
    api.server.use(exhibitionsHandler(exhibitions(exhibition(), finishedExhibition())));
    renderArena();

    const live = await screen.findByRole("list", { name: "Playing now" });
    expect(within(live).getAllByRole("listitem")).toHaveLength(1);
    expect(live).toHaveTextContent(
      "3-point match: Claude Opus 5.5 (Hard) as White against TD 1-ply as Black",
    );
    expect(live).toHaveTextContent("Score: White 1, Black 0");
    expect(live).toHaveTextContent(
      "A paid model plays: its calls count against the daily budget.",
    );
    const watch = within(live).getByRole("link", { name: /^Watch the 3-point match/ });
    expect(watch).toHaveTextContent("Watch");
    expect(watch).toHaveAttribute("href", `/arena/${EXHIBITION_ID}`);
    const done = screen.getByRole("list", { name: "Finished recently" });
    expect(done).toHaveTextContent(
      "1-point match: Random as White against Heuristic as Black",
    );
    expect(done).toHaveTextContent("Won by Black, 1 to 0");
    expect(done).not.toHaveTextContent("paid model");
    expect(
      within(done).getByRole("link", { name: /^Replay the 1-point match/ }),
    ).toHaveAttribute("href", "/matches/m-01a2a7ef/replay");
  });

  it("says so when nothing is running, and shows no list of finished matches when there are none", async () => {
    renderArena();

    expect(await screen.findByText(/No match between bots is running/)).toBeVisible();
    expect(screen.queryByRole("list", { name: "Playing now" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Finished recently" })).toBeNull();
    expect(screen.getByText(/updates by itself/)).toBeVisible();
  });

  it("asks again by itself while it is open", async () => {
    renderArena(40);
    await screen.findByText(/No match between bots is running/);

    api.server.use(exhibitionsHandler(exhibitions(exhibition())));

    expect(
      await screen.findByRole("link", { name: /^Watch the 3-point match/ }),
    ).toBeVisible();
    expect(screen.queryByText(/No match between bots is running/)).toBeNull();
  });

  it("shows a skeleton status while it loads", () => {
    renderArena();

    expect(screen.getByText("Loading the matches…")).toBeVisible();
  });

  it("says why the list could not load, and loads it on Try again", async () => {
    api.server.use(networkErrorHandler("get", "/api/v1/arena/matches"));
    renderArena();

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Can't reach the server.");

    api.server.use(exhibitionsHandler(exhibitions(finishedExhibition())));
    await userEvent.click(within(alert).getByRole("button", { name: "Try again" }));

    expect(
      await screen.findByRole("list", { name: "Finished recently" }),
    ).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("keeps the list it has when a refresh fails", async () => {
    api.server.use(exhibitionsHandler(exhibitions(exhibition())));
    renderArena(40);
    await screen.findByRole("list", { name: "Playing now" });

    api.server.use(networkErrorHandler("get", "/api/v1/arena/matches"));
    await waitFor(() => {
      expect(
        api.calls().filter((call) => call === "GET /api/v1/arena/matches").length,
      ).toBeGreaterThan(1);
    });

    expect(screen.getByRole("list", { name: "Playing now" })).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("ArenaPage's form", () => {
  it("offers the catalogue to each side, in the server's order, and starts with two different bots", async () => {
    await renderLoaded();

    const names = (group: HTMLElement) =>
      within(group)
        .getAllByRole("radio")
        .map((radio) => radio.getAttribute("value"));
    expect(names(white())).toEqual(names(black()));
    expect(names(white())).toEqual([
      "bot-random",
      "bot-heuristic",
      "bot-td-0ply",
      "bot-td-1ply",
      "bot-claude-haiku-5-5",
      "bot-claude-sonnet-5-5",
      "bot-claude-opus-5-5",
    ]);
    expect(within(white()).getByRole("radio", { name: "Random" })).toBeChecked();
    expect(within(black()).getByRole("radio", { name: "Heuristic" })).toBeChecked();
    expect(screen.getByRole("spinbutton", { name: "Points to win" })).toHaveValue(1);
  });

  it("says the ratings' meaning once, not under each list", async () => {
    await renderLoaded();

    expect(
      screen.getAllByText(/Ratings compare these bots with each other only/),
    ).toHaveLength(1);
  });

  it("starts a match between two bots, a level for each model, and reports its id", async () => {
    const { onStarted } = await renderLoaded();

    await userEvent.click(
      within(white()).getByRole("radio", { name: "Claude Opus 5.5" }),
    );
    expect(
      within(within(white()).getByRole("group", { name: "Difficulty" })).getByRole(
        "radio",
        {
          name: "Hard",
        },
      ),
    ).toBeChecked();
    await userEvent.click(within(white()).getByRole("radio", { name: "Easy" }));
    await userEvent.click(within(black()).getByRole("radio", { name: "TD 1-ply" }));
    await userEvent.clear(screen.getByRole("spinbutton", { name: "Points to win" }));
    await userEvent.type(
      screen.getByRole("spinbutton", { name: "Points to win" }),
      "3",
    );
    await userEvent.click(startButton());

    await waitFor(() => {
      expect(onStarted).toHaveBeenCalledWith(EXHIBITION_ID);
    });
    expect(await startBody()).toEqual({
      white: "bot-claude-opus-5-5",
      black: "bot-td-1ply",
      format: { type: "match", length: 3 },
      white_difficulty: "easy",
      black_difficulty: null,
    });
  });

  it("lets a bot play itself, and starts a money game", async () => {
    await renderLoaded();

    await userEvent.click(within(black()).getByRole("radio", { name: "Random" }));
    await userEvent.click(screen.getByRole("radio", { name: "A money game" }));
    await userEvent.click(screen.getByRole("checkbox", { name: /Jacoby rule/ }));
    await userEvent.click(startButton());

    await waitFor(async () => {
      expect(await startBody()).toEqual({
        white: "bot-random",
        black: "bot-random",
        format: { type: "money", jacoby: true },
        white_difficulty: null,
        black_difficulty: null,
      });
    });
  });

  it("refuses a wrong length without asking the server", async () => {
    await renderLoaded();

    await userEvent.clear(screen.getByRole("spinbutton", { name: "Points to win" }));
    await userEvent.type(
      screen.getByRole("spinbutton", { name: "Points to win" }),
      "99",
    );
    await userEvent.click(startButton());

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Choose a whole number of points from 1 to 64.",
    );
    expect(screen.getByRole("spinbutton", { name: "Points to win" })).toBeInvalid();
    expect(api.calls()).not.toContain("POST /api/v1/arena/matches");
  });

  it("says in words that the arena is full, and clears the message when the choice changes", async () => {
    await renderLoaded();
    api.server.use(
      refusalHandler("post", "/api/v1/arena/matches", 409, "LIMIT_REACHED"),
    );

    await userEvent.click(startButton());

    expect(await screen.findByRole("alert")).toHaveTextContent(/The arena is full/);
    await userEvent.click(within(white()).getByRole("radio", { name: "TD 0-ply" }));
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("asks the catalogue again when a bot is gone, and says so", async () => {
    await renderLoaded();
    api.server.use(
      refusalHandler("post", "/api/v1/arena/matches", 409, "BOT_UNAVAILABLE"),
    );
    const before = api.calls().filter((call) => call === "GET /api/v1/bots").length;

    await userEvent.click(startButton());

    expect(await screen.findByRole("alert")).toHaveTextContent(
      /not available any more/,
    );
    await waitFor(() => {
      expect(api.calls().filter((call) => call === "GET /api/v1/bots").length).toBe(
        before + 1,
      );
    });
  });

  it("falls back from a bot that became unavailable", async () => {
    await renderLoaded();
    await userEvent.click(within(white()).getByRole("radio", { name: "TD 0-ply" }));
    const wire = claudeCatalogue();
    api.server.use(
      catalogueHandler({
        ...wire,
        bots: wire.bots.map((bot) =>
          bot.id === "bot-td-0ply" ? { ...bot, available: false } : bot,
        ),
      }),
      refusalHandler("post", "/api/v1/arena/matches", 409, "BOT_UNAVAILABLE"),
    );

    await userEvent.click(startButton());

    await waitFor(() => {
      expect(within(white()).getByRole("radio", { name: "TD 0-ply" })).toBeDisabled();
    });
    expect(within(white()).getByRole("radio", { name: "Random" })).toBeChecked();
  });

  it("cannot start without a bot: the ladder's catalogue failing, or none available", async () => {
    api.server.use(networkErrorHandler("get", "/api/v1/bots"));
    renderArena();

    expect(
      (await screen.findAllByText("The list of opponents could not be loaded."))[0],
    ).toBeVisible();
    expect(startButton()).toBeDisabled();

    api.server.use(catalogueHandler(ladderCatalogue()));
    const [retry] = screen.getAllByRole("button", { name: "Try again" });
    await userEvent.click(retry ?? screen.getByRole("button", { name: "Try again" }));

    expect(await screen.findAllByRole("radio", { name: "Random" })).toHaveLength(2);
    expect(startButton()).toBeEnabled();
  });

  it("runs with the keyboard alone: arrows choose, Enter starts", async () => {
    const { onStarted } = await renderLoaded();

    within(white()).getByRole("radio", { name: "Random" }).focus();
    await userEvent.keyboard("{ArrowDown}{ArrowDown}");
    expect(within(white()).getByRole("radio", { name: "TD 0-ply" })).toBeChecked();
    screen.getByRole("spinbutton", { name: "Points to win" }).focus();
    await userEvent.keyboard("{Enter}");

    await waitFor(() => {
      expect(onStarted).toHaveBeenCalledWith(EXHIBITION_ID);
    });
  });

  it("starts nothing twice while a start is in flight", async () => {
    api.server.use(
      http.post("/api/v1/arena/matches", async () => {
        await new Promise((resolve) => setTimeout(resolve, 60));
        return HttpResponse.json(exhibition(), { status: 201 });
      }),
    );
    await renderLoaded();

    await userEvent.click(startButton());

    expect(screen.getByRole("button", { name: "Starting…" })).toBeDisabled();
  });
});

describe("ArenaPage's accessibility", () => {
  it("has no axe violations, with a list of matches and the form", async () => {
    api.server.use(exhibitionsHandler(exhibitions(exhibition(), finishedExhibition())));
    const { view } = renderArena();
    await screen.findByRole("list", { name: "Playing now" });
    await screen.findAllByRole("radio", { name: "Random" });

    expect(await axeViolations(view.container)).toEqual([]);
  });

  it("names the page, its two groups and its form", async () => {
    await renderLoaded();

    expect(screen.getByRole("heading", { level: 1, name: "The arena" })).toBeVisible();
    expect(screen.getByRole("form", { name: "New bot match" })).toBeVisible();
    expect(
      screen.getByRole("heading", { level: 2, name: "Start a bot match" }),
    ).toBeVisible();
    expect(
      screen.getByRole("heading", { level: 2, name: "Bot matches" }),
    ).toBeVisible();
  });
});
