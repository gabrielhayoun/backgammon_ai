import { screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import { Preferences, PREFERENCES_STORAGE_KEY } from "../../shared/preferences";
import { axeViolations } from "../../test/axe";
import { claudeCatalogue, ladderBot, ladderCatalogue } from "../../test/bot-catalogue";
import { MemoryStorage } from "../../test/memory-storage";
import {
  catalogueHandler,
  guestSessionHandler,
  networkErrorHandler,
  refusalHandler,
  setupMockApi,
  startMatchHandler,
} from "../../test/mock-api";
import { newMatchSnapshot } from "../../test/protocol-frames";
import { renderWithProviders } from "../../test/render-app";
import { PlayPage } from "./PlayPage";

const api = setupMockApi(
  catalogueHandler(ladderCatalogue()),
  guestSessionHandler(),
  startMatchHandler(newMatchSnapshot(1, "m-42")),
);

function renderPlayPage(storage = new MemoryStorage()) {
  const onStarted = vi.fn<(matchId: string) => void>();
  const preferences = new Preferences(storage);
  const view = renderWithProviders(
    <PlayPage onStarted={onStarted} preferences={preferences} />,
  );
  const form = within(screen.getByRole("form", { name: "New game" }));
  return { onStarted, form, storage, preferences, view };
}

/** The page once the catalogue has loaded: its first bot is there. */
async function renderLoaded(storage = new MemoryStorage()) {
  const page = renderPlayPage(storage);
  await page.form.findByRole("radio", { name: "Random" });
  return page;
}

async function startButton() {
  return screen.findByRole("button", { name: "Start the game" });
}

function opponents(): string[] {
  return screen
    .getAllByRole("radio")
    .map((radio) => radio.getAttribute("value") ?? "")
    .filter((value) => value.startsWith("bot-") || value === "hot_seat");
}

describe("PlayPage with the ladder", () => {
  it("lists the bots in the server's order, then hot-seat, with a 5-point match chosen", async () => {
    const { form } = await renderLoaded();

    expect(
      screen.getByRole("heading", { level: 1, name: "Play backgammon" }),
    ).toBeVisible();
    expect(form.getByRole("group", { name: "Opponent" })).toBeVisible();
    expect(opponents()).toEqual([
      "bot-random",
      "bot-heuristic",
      "bot-td-0ply",
      "bot-td-1ply",
      "hot_seat",
    ]);
    expect(form.getByRole("radio", { name: "Random" })).toBeChecked();
    expect(
      form.getByRole("radio", { name: "Two players on this device (hot-seat)" }),
    ).not.toBeChecked();
    expect(form.getByRole("radio", { name: "A match" })).toBeChecked();
    expect(form.getByRole("spinbutton", { name: "Points to win" })).toHaveValue(5);
    expect(form.getByRole("radio", { name: "A money game" })).not.toBeChecked();
    expect(form.getByRole("checkbox", { name: /Jacoby rule/ })).toBeDisabled();
  });

  it("describes each bot by its summary and its rating, as text", async () => {
    const { form } = await renderLoaded();

    expect(form.getByRole("radio", { name: "Random" })).toHaveAccessibleDescription(
      "Plays a random legal play. Never doubles. Rating 1264 (won 12 of 300 rated matches). Against PubEval: \u22120.80 points a game (95% range \u22120.90 to \u22120.70).",
    );
    expect(form.getByRole("radio", { name: "Heuristic" })).toHaveAccessibleDescription(
      /^Plays by a few rules of thumb\. Rating 1459 \(won 150 of 300 rated matches\)\. Against PubEval: \+0\.19 points a game/,
    );
    // A bot with no rating has none shown.
    expect(form.getByRole("radio", { name: "TD 1-ply" })).toHaveAccessibleDescription(
      "The TD-Gammon network, looking one roll ahead.",
    );
  });

  it("says what the ratings rest on, once", async () => {
    const { form } = await renderLoaded();

    expect(
      form.getByText(
        "Ratings compare these bots with each other only, never with people: each came from 5-point matches played with the doubling cube, every bot starting at 1500. The run of 2026-12-25 rated 1500 matches, 100 for each pair of bots.",
      ),
    ).toBeVisible();
  });

  it("leaves out the caption when no bot has a rating", async () => {
    api.server.use(
      catalogueHandler({
        bots: [ladderBot("bot-a", 1)],
        ratings_run: ladderCatalogue().ratings_run,
      }),
    );
    const { form } = renderPlayPage();
    await form.findByRole("radio", { name: "A" });

    expect(screen.queryByText(/Ratings compare/)).not.toBeInTheDocument();
  });

  it("offers no difficulty, and says nothing of Claude, without Claude in the catalogue", async () => {
    const { form } = await renderLoaded();

    expect(form.queryByRole("group", { name: "Difficulty" })).not.toBeInTheDocument();
    expect(document.body).not.toHaveTextContent(/claude/i);
  });

  it("shows the board set up for a new game beside the form", async () => {
    await renderLoaded();

    const board = within(
      screen.getByRole("group", { name: "The board, set up for a new game" }),
    );
    expect(board.getAllByRole("button")).toHaveLength(27);
    expect(
      board.getByRole("button", { name: "Point 6: 5 White checkers" }),
    ).toBeVisible();
    expect(screen.getByText("Pip counts: White 167, Black 167")).toBeInTheDocument();
  });

  it("starts a match against the first bot as a guest, and reports its id", async () => {
    const { onStarted } = await renderLoaded();

    await userEvent.click(await startButton());

    await vi.waitFor(() => {
      expect(onStarted).toHaveBeenCalledWith("m-42");
    });
    expect(api.calls()).toEqual([
      "GET /api/v1/bots",
      "POST /api/v1/guest-sessions",
      "POST /api/v1/matches",
    ]);
    expect(await api.requests[2]?.json()).toEqual({
      opponent: "bot-random",
      format: { type: "match", length: 5 },
      difficulty: null,
    });
  });

  it("starts a match against the bot chosen", async () => {
    const { onStarted, form } = await renderLoaded();

    await userEvent.click(form.getByRole("radio", { name: "TD 0-ply" }));
    await userEvent.click(await startButton());

    await vi.waitFor(() => {
      expect(onStarted).toHaveBeenCalled();
    });
    expect(await api.requests[2]?.json()).toEqual({
      opponent: "bot-td-0ply",
      format: { type: "match", length: 5 },
      difficulty: null,
    });
  });

  it("moves the choice with the arrow keys, which stay inside one group", async () => {
    const { form } = await renderLoaded();
    form.getByRole("radio", { name: "Random" }).focus();

    await userEvent.keyboard("{ArrowDown}");
    expect(form.getByRole("radio", { name: "Heuristic" })).toBeChecked();
    await userEvent.keyboard("{ArrowDown}{ArrowDown}{ArrowDown}");
    expect(
      form.getByRole("radio", { name: "Two players on this device (hot-seat)" }),
    ).toBeChecked();
  });

  it("starts a money game in hot-seat with the Jacoby rule", async () => {
    const { onStarted, form } = await renderLoaded();

    await userEvent.click(
      form.getByRole("radio", { name: "Two players on this device (hot-seat)" }),
    );
    await userEvent.click(form.getByRole("radio", { name: "A money game" }));
    expect(form.getByRole("spinbutton", { name: "Points to win" })).toBeDisabled();
    await userEvent.click(form.getByRole("checkbox", { name: /Jacoby rule/ }));
    await userEvent.click(await startButton());

    await vi.waitFor(() => {
      expect(onStarted).toHaveBeenCalled();
    });
    expect(await api.requests[2]?.json()).toEqual({
      opponent: "hot_seat",
      format: { type: "money", jacoby: true },
      difficulty: null,
    });
  });

  it("starts a match to the number of points chosen", async () => {
    const { onStarted, form } = await renderLoaded();
    const points = form.getByRole("spinbutton", { name: "Points to win" });

    await userEvent.clear(points);
    await userEvent.type(points, "7");
    await userEvent.click(await startButton());

    await vi.waitFor(() => {
      expect(onStarted).toHaveBeenCalled();
    });
    expect(await api.requests[2]?.json()).toMatchObject({ format: { length: 7 } });
  });

  it("refuses a length out of range without asking the server", async () => {
    const { onStarted, form } = await renderLoaded();
    const points = form.getByRole("spinbutton", { name: "Points to win" });

    await userEvent.clear(points);
    await userEvent.type(points, "0");
    await userEvent.click(await startButton());

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Choose a whole number of points from 1 to 64.",
    );
    expect(points).toHaveAttribute("aria-invalid", "true");
    expect(onStarted).not.toHaveBeenCalled();
    expect(api.calls()).toEqual(["GET /api/v1/bots"]);
  });

  it("says why the server refused, and takes the sentence back when the choice changes", async () => {
    api.server.use(refusalHandler("post", "/api/v1/matches", 403, "FORBIDDEN"));
    const { onStarted, form } = await renderLoaded();

    await userEvent.click(await startButton());

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "You are not allowed to do that.",
    );
    expect(onStarted).not.toHaveBeenCalled();
    await userEvent.click(form.getByRole("radio", { name: "Heuristic" }));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("says too many matches in progress, and does not ask for the list again", async () => {
    api.server.use(refusalHandler("post", "/api/v1/matches", 409, "LIMIT_REACHED"));
    await renderLoaded();

    await userEvent.click(await startButton());

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Too many requests, or too many matches in progress: finish or resign one of your matches, or wait a moment, then try again.",
    );
    expect(api.calls().filter((call) => call === "GET /api/v1/bots")).toHaveLength(1);
  });

  it("says when the server cannot be reached", async () => {
    api.server.use(networkErrorHandler("post", "/api/v1/guest-sessions"));
    await renderLoaded();

    await userEvent.click(await startButton());

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Can't reach the server.",
    );
  });

  it("shows that the game is starting, and accepts no second start meanwhile", async () => {
    let answer: (() => void) | undefined;
    api.server.use(
      http.post("/api/v1/matches", async () => {
        await new Promise<void>((resolve) => {
          answer = resolve;
        });
        return HttpResponse.json(newMatchSnapshot(1, "m-42"), { status: 201 });
      }),
    );
    const { onStarted } = await renderLoaded();

    await userEvent.click(await startButton());

    const starting = await screen.findByRole("button", { name: "Starting…" });
    expect(starting).toBeDisabled();
    answer?.();
    await vi.waitFor(() => {
      expect(onStarted).toHaveBeenCalledTimes(1);
    });
  });

  it("has no accessibility violation", async () => {
    const { view } = await renderLoaded();

    expect(await axeViolations(view.container)).toEqual([]);
  });
});

describe("PlayPage with Claude in the catalogue", () => {
  const OPUS = "Claude Opus 5.5";

  async function renderWithClaude() {
    api.server.use(catalogueHandler(claudeCatalogue()));
    const page = renderPlayPage();
    await page.form.findByRole("radio", { name: OPUS });
    return page;
  }

  it("lists Claude's models after the ladder, from the catalogue", async () => {
    const { form } = await renderWithClaude();

    expect(opponents()).toEqual([
      "bot-random",
      "bot-heuristic",
      "bot-td-0ply",
      "bot-td-1ply",
      "bot-claude-haiku-5-5",
      "bot-claude-sonnet-5-5",
      "bot-claude-opus-5-5",
      "hot_seat",
    ]);
    expect(form.queryByRole("group", { name: "Difficulty" })).not.toBeInTheDocument();
  });

  it("reveals the difficulty of the model chosen, at the model's default, and sends it", async () => {
    const { onStarted, form } = await renderWithClaude();

    await userEvent.click(form.getByRole("radio", { name: OPUS }));
    const levels = within(form.getByRole("group", { name: "Difficulty" }));
    expect(
      levels.getAllByRole("radio").map((radio) => radio.getAttribute("value")),
    ).toEqual(["easy", "medium", "hard"]);
    expect(levels.getByRole("radio", { name: "Hard" })).toBeChecked();
    await userEvent.click(levels.getByRole("radio", { name: "Easy" }));
    await userEvent.click(await startButton());

    await vi.waitFor(() => {
      expect(onStarted).toHaveBeenCalled();
    });
    expect(await api.requests.at(-1)?.json()).toEqual({
      opponent: "bot-claude-opus-5-5",
      format: { type: "match", length: 5 },
      difficulty: "easy",
    });
  });

  it("sends the default level when none is chosen, and none for the ladder", async () => {
    const { onStarted, form } = await renderWithClaude();

    await userEvent.click(form.getByRole("radio", { name: "Claude Haiku 5.5" }));
    expect(form.getByRole("radio", { name: "Medium" })).toBeChecked();
    await userEvent.click(await startButton());
    await vi.waitFor(() => {
      expect(onStarted).toHaveBeenCalledTimes(1);
    });

    expect(await api.requests.at(-1)?.json()).toMatchObject({
      opponent: "bot-claude-haiku-5-5",
      difficulty: "medium",
    });
  });

  it("hides the difficulty again when another opponent is chosen", async () => {
    const { form } = await renderWithClaude();

    await userEvent.click(form.getByRole("radio", { name: OPUS }));
    expect(form.getByRole("group", { name: "Difficulty" })).toBeVisible();
    await userEvent.click(form.getByRole("radio", { name: "Heuristic" }));

    expect(form.queryByRole("group", { name: "Difficulty" })).not.toBeInTheDocument();
  });

  it("says the bot is gone when the server refuses it, asks for the list again, and falls back", async () => {
    const { form } = await renderWithClaude();
    await userEvent.click(form.getByRole("radio", { name: OPUS }));
    api.server.use(
      refusalHandler("post", "/api/v1/matches", 409, "BOT_UNAVAILABLE"),
      catalogueHandler(ladderCatalogue()),
    );

    await userEvent.click(await startButton());

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "That opponent is not available any more: the list has been updated, choose another one.",
    );
    await waitFor(() => {
      expect(form.queryByRole("radio", { name: OPUS })).not.toBeInTheDocument();
    });
    expect(form.getByRole("radio", { name: "Random" })).toBeChecked();
    expect(form.queryByRole("group", { name: "Difficulty" })).not.toBeInTheDocument();
    expect(api.calls().filter((call) => call === "GET /api/v1/bots")).toHaveLength(2);
  });

  it("has no accessibility violation with the difficulty shown", async () => {
    const { form, view } = await renderWithClaude();

    await userEvent.click(form.getByRole("radio", { name: OPUS }));

    expect(await axeViolations(view.container)).toEqual([]);
  });
});

describe("PlayPage remembering the last game", () => {
  it("restores the opponent, difficulty and format of the game that started", async () => {
    api.server.use(catalogueHandler(claudeCatalogue()));
    const first = renderPlayPage();
    await first.form.findByRole("radio", { name: "Claude Opus 5.5" });
    await userEvent.click(first.form.getByRole("radio", { name: "Claude Opus 5.5" }));
    await userEvent.click(first.form.getByRole("radio", { name: "Easy" }));
    await userEvent.click(first.form.getByRole("radio", { name: "A money game" }));
    await userEvent.click(first.form.getByRole("checkbox", { name: /Jacoby rule/ }));
    await userEvent.click(await startButton());
    await vi.waitFor(() => {
      expect(first.onStarted).toHaveBeenCalled();
    });
    first.view.unmount();

    const again = renderPlayPage(first.storage);
    await again.form.findByRole("radio", { name: "Claude Opus 5.5" });

    expect(again.form.getByRole("radio", { name: "Claude Opus 5.5" })).toBeChecked();
    expect(again.form.getByRole("radio", { name: "Easy" })).toBeChecked();
    expect(again.form.getByRole("radio", { name: "A money game" })).toBeChecked();
    expect(again.form.getByRole("checkbox", { name: /Jacoby rule/ })).toBeChecked();
  });

  it("remembers hot-seat, and a 3-point match", async () => {
    const first = await renderLoaded();
    const points = first.form.getByRole("spinbutton", { name: "Points to win" });
    await userEvent.click(
      first.form.getByRole("radio", { name: "Two players on this device (hot-seat)" }),
    );
    await userEvent.clear(points);
    await userEvent.type(points, "3");
    await userEvent.click(await startButton());
    await vi.waitFor(() => {
      expect(first.onStarted).toHaveBeenCalled();
    });
    first.view.unmount();

    const again = renderPlayPage(first.storage);

    expect(
      again.form.getByRole("radio", { name: "Two players on this device (hot-seat)" }),
    ).toBeChecked();
    expect(again.form.getByRole("spinbutton", { name: "Points to win" })).toHaveValue(
      3,
    );
  });

  it("remembers nothing from a start that was refused", async () => {
    api.server.use(refusalHandler("post", "/api/v1/matches", 409, "LIMIT_REACHED"));
    const page = await renderLoaded();
    await userEvent.click(page.form.getByRole("radio", { name: "TD 0-ply" }));

    await userEvent.click(await startButton());
    await screen.findByRole("alert");

    expect(page.storage.items.get(PREFERENCES_STORAGE_KEY)).toBeUndefined();
  });

  it("falls back to the first rung when the stored bot is no longer listed", async () => {
    const storage = new MemoryStorage();
    new Preferences(storage).setNewGame({
      opponent: { kind: "bot", id: "bot-claude-opus-5-5" },
      difficulty: "easy",
      format: "match",
      length: 5,
      jacoby: false,
    });
    const { form, onStarted } = await renderLoaded(storage);

    expect(form.getByRole("radio", { name: "Random" })).toBeChecked();
    expect(form.queryByRole("group", { name: "Difficulty" })).not.toBeInTheDocument();
    await userEvent.click(await startButton());
    await vi.waitFor(() => {
      expect(onStarted).toHaveBeenCalled();
    });
    expect(await api.requests[2]?.json()).toMatchObject({
      opponent: "bot-random",
      difficulty: null,
    });
  });

  it("falls back to the bot's default when the stored level is not offered", async () => {
    api.server.use(
      catalogueHandler({
        bots: [
          {
            ...ladderBot("bot-a", 1),
            display_name: "Level bot",
            difficulties: ["easy", "medium"],
            default_difficulty: "medium",
          },
        ],
        ratings_run: null,
      }),
    );
    const storage = new MemoryStorage();
    new Preferences(storage).setNewGame({
      opponent: { kind: "bot", id: "bot-a" },
      difficulty: "hard",
      format: "match",
      length: 5,
      jacoby: false,
    });
    const { form } = renderPlayPage(storage);
    await form.findByRole("radio", { name: "Level bot" });

    expect(form.getByRole("radio", { name: "Medium" })).toBeChecked();
  });
});

describe("PlayPage while the list loads, and when it fails", () => {
  it("shows a skeleton, and still starts a game in hot-seat", async () => {
    let release: (() => void) | undefined;
    api.server.use(
      http.get("/api/v1/bots", async () => {
        await new Promise<void>((resolve) => {
          release = resolve;
        });
        return HttpResponse.json(ladderCatalogue());
      }),
    );
    const { form, onStarted, view } = renderPlayPage();

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Loading the opponents…",
    );
    expect(form.queryByRole("radio", { name: "Random" })).not.toBeInTheDocument();
    expect(await startButton()).toBeDisabled();
    expect(await axeViolations(view.container)).toEqual([]);
    await userEvent.click(
      form.getByRole("radio", { name: "Two players on this device (hot-seat)" }),
    );
    await userEvent.click(await startButton());
    await vi.waitFor(() => {
      expect(onStarted).toHaveBeenCalled();
    });
    release?.();
  });

  it("starts nothing, and says so, when asked to with no opponent in force", async () => {
    let release: (() => void) | undefined;
    api.server.use(
      http.get("/api/v1/bots", async () => {
        await new Promise<void>((resolve) => {
          release = resolve;
        });
        return HttpResponse.json(ladderCatalogue());
      }),
    );
    const { view, onStarted } = renderPlayPage();
    await screen.findByRole("status");

    // Enter in a field can submit a form whose button is off in some browsers.
    fireSubmit(screen.getByRole("form", { name: "New game" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Choose who to play.");
    expect(onStarted).not.toHaveBeenCalled();
    release?.();
    view.unmount();
  });

  it("shows the failure with a retry, offers hot-seat, and recovers", async () => {
    api.server.use(networkErrorHandler("get", "/api/v1/bots"));
    const { form, view } = renderPlayPage();

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The list of opponents could not be loaded.");
    expect(alert).toHaveTextContent("Can't reach the server.");
    expect(
      form.getByRole("radio", { name: "Two players on this device (hot-seat)" }),
    ).toBeEnabled();
    expect(await startButton()).toBeDisabled();
    expect(await axeViolations(view.container)).toEqual([]);

    api.server.use(catalogueHandler(ladderCatalogue()));
    await userEvent.click(form.getByRole("button", { name: "Try again" }));

    expect(await form.findByRole("radio", { name: "Random" })).toBeChecked();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("starts a game in hot-seat when the list cannot be loaded", async () => {
    api.server.use(networkErrorHandler("get", "/api/v1/bots"));
    const { form, onStarted } = renderPlayPage();
    await screen.findByRole("alert");

    await userEvent.click(
      form.getByRole("radio", { name: "Two players on this device (hot-seat)" }),
    );
    await userEvent.click(await startButton());

    await vi.waitFor(() => {
      expect(onStarted).toHaveBeenCalled();
    });
    expect(await api.requests.at(-1)?.json()).toMatchObject({ opponent: "hot_seat" });
  });

  it("refuses a list that is out of order, as a failure", async () => {
    const wire = ladderCatalogue();
    api.server.use(catalogueHandler({ ...wire, bots: [...wire.bots].reverse() }));
    renderPlayPage();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The list of opponents could not be loaded.",
    );
  });

  it("lists a bot that is not available, disabled, and never selects it", async () => {
    api.server.use(
      catalogueHandler({
        bots: [
          ladderBot("bot-a", 1, { display_name: "Alpha", available: false }),
          ladderBot("bot-b", 2, { display_name: "Beta" }),
        ],
        ratings_run: null,
      }),
    );
    const { form } = renderPlayPage();
    await form.findByRole("radio", { name: "Beta" });

    const alpha = form.getByRole("radio", { name: "Alpha" });
    expect(alpha).toBeDisabled();
    expect(alpha).not.toBeChecked();
    expect(alpha).toHaveAccessibleDescription(/Not available right now\./);
    expect(form.getByRole("radio", { name: "Beta" })).toBeChecked();
  });

  it("cannot start when no bot is available, until hot-seat is chosen", async () => {
    api.server.use(
      catalogueHandler({
        bots: [ladderBot("bot-a", 1, { display_name: "Alpha", available: false })],
        ratings_run: null,
      }),
    );
    const { form } = renderPlayPage();
    await form.findByRole("radio", { name: "Alpha" });

    expect(await startButton()).toBeDisabled();
    await userEvent.click(
      form.getByRole("radio", { name: "Two players on this device (hot-seat)" }),
    );
    expect(await startButton()).toBeEnabled();
  });
});

function fireSubmit(form: HTMLElement): void {
  form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
}
