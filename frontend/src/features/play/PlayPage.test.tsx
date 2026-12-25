import { screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import {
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
  guestSessionHandler(),
  startMatchHandler(newMatchSnapshot(1, "m-42")),
);

function renderPlayPage() {
  const onStarted = vi.fn<(matchId: string) => void>();
  renderWithProviders(<PlayPage onStarted={onStarted} />);
  const form = within(screen.getByRole("form", { name: "New game" }));
  return { onStarted, form };
}

async function startButton() {
  return screen.findByRole("button", { name: "Start the game" });
}

describe("PlayPage", () => {
  it("offers a 5-point match against Random by default", () => {
    const { form } = renderPlayPage();

    expect(
      screen.getByRole("heading", { level: 1, name: "Play backgammon" }),
    ).toBeVisible();
    expect(form.getByRole("radio", { name: "The Random bot" })).toBeChecked();
    expect(
      form.getByRole("radio", { name: /Two players on this device/ }),
    ).not.toBeChecked();
    expect(form.getByRole("radio", { name: "A match" })).toBeChecked();
    expect(form.getByRole("spinbutton", { name: "Points to win" })).toHaveValue(5);
    expect(form.getByRole("radio", { name: "A money game" })).not.toBeChecked();
    expect(form.getByRole("checkbox", { name: /Jacoby rule/ })).toBeDisabled();
  });

  it("shows the board set up for a new game beside the form", () => {
    renderPlayPage();

    const board = within(
      screen.getByRole("group", { name: "The board, set up for a new game" }),
    );
    expect(board.getAllByRole("button")).toHaveLength(27);
    expect(
      board.getByRole("button", { name: "Point 6: 5 White checkers" }),
    ).toBeVisible();
    expect(screen.getByText("Pip counts: White 167, Black 167")).toBeInTheDocument();
  });

  it("starts a match against Random as a guest, and reports its id", async () => {
    const { onStarted } = renderPlayPage();

    await userEvent.click(await startButton());

    await vi.waitFor(() => {
      expect(onStarted).toHaveBeenCalledWith("m-42");
    });
    expect(api.calls()).toEqual([
      "POST /api/v1/guest-sessions",
      "POST /api/v1/matches",
    ]);
    expect(await api.requests[1]?.json()).toEqual({
      opponent: "random",
      format: { type: "match", length: 5 },
      difficulty: null,
    });
  });

  it("starts a money game in hot-seat with the Jacoby rule", async () => {
    const { onStarted, form } = renderPlayPage();

    await userEvent.click(
      form.getByRole("radio", { name: /Two players on this device/ }),
    );
    await userEvent.click(form.getByRole("radio", { name: "A money game" }));
    expect(form.getByRole("spinbutton", { name: "Points to win" })).toBeDisabled();
    await userEvent.click(form.getByRole("checkbox", { name: /Jacoby rule/ }));
    await userEvent.click(await startButton());

    await vi.waitFor(() => {
      expect(onStarted).toHaveBeenCalled();
    });
    expect(await api.requests[1]?.json()).toEqual({
      opponent: "hot_seat",
      format: { type: "money", jacoby: true },
      difficulty: null,
    });
  });

  it("starts a match to the number of points chosen", async () => {
    const { onStarted, form } = renderPlayPage();
    const points = form.getByRole("spinbutton", { name: "Points to win" });

    await userEvent.clear(points);
    await userEvent.type(points, "7");
    await userEvent.click(await startButton());

    await vi.waitFor(() => {
      expect(onStarted).toHaveBeenCalled();
    });
    expect(await api.requests[1]?.json()).toMatchObject({ format: { length: 7 } });
  });

  it("refuses a length out of range without asking the server", async () => {
    const { onStarted, form } = renderPlayPage();
    const points = form.getByRole("spinbutton", { name: "Points to win" });

    await userEvent.clear(points);
    await userEvent.type(points, "0");
    await userEvent.click(await startButton());

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Choose a whole number of points from 1 to 64.",
    );
    expect(points).toHaveAttribute("aria-invalid", "true");
    expect(onStarted).not.toHaveBeenCalled();
    expect(api.calls()).toEqual([]);
  });

  it("says why the server refused", async () => {
    api.server.use(refusalHandler("post", "/api/v1/matches", 403, "FORBIDDEN"));
    const { onStarted } = renderPlayPage();

    await userEvent.click(await startButton());

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "You are not allowed to do that.",
    );
    expect(onStarted).not.toHaveBeenCalled();
  });

  it("says when the server cannot be reached", async () => {
    api.server.use(networkErrorHandler("post", "/api/v1/guest-sessions"));
    renderPlayPage();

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
    const { onStarted } = renderPlayPage();

    await userEvent.click(await startButton());

    const starting = await screen.findByRole("button", { name: "Starting…" });
    expect(starting).toBeDisabled();
    answer?.();
    await vi.waitFor(() => {
      expect(onStarted).toHaveBeenCalledTimes(1);
    });
  });
});
