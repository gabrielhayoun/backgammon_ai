import { act, screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { createTestSession } from "../../test/game-sessions";
import {
  decisionFrame,
  errorFrame,
  eventFrame,
  GUEST_ALICE,
  newMatchSnapshot,
  presenceFrame,
} from "../../test/protocol-frames";
import { renderWithProviders } from "../../test/render-app";
import { toUser } from "../../shared/match";
import { GameRoom } from "./GameRoom";

const ALICE = toUser(GUEST_ALICE);
const FIRST_ID = "01a2a7ec-2200-7000-8000-000000000000";

function renderRoom(seq = 1) {
  const test = createTestSession(newMatchSnapshot(seq));
  const onReload = vi.fn<() => void>();
  renderWithProviders(
    <GameRoom session={test.session} me={ALICE} onReload={onReload} />,
  );
  return { ...test, onReload };
}

/** Accepts the room's connection, and delivers frames as the server would. */
function serve(server: ReturnType<typeof renderRoom>["server"], ...frames: unknown[]) {
  const connection = server.connections.at(-1);
  act(() => {
    for (const frame of frames) {
      connection?.deliver(frame);
    }
  });
  return connection;
}

function openConnection(server: ReturnType<typeof renderRoom>["server"]) {
  act(() => {
    server.accept();
  });
  return server.last;
}

describe("GameRoom", () => {
  it("connects, says hello with its seq, and names the match and its players", () => {
    const { server } = renderRoom(1);

    expect(screen.getByRole("status", { name: "Connection" })).toHaveTextContent(
      "Connecting to the match…",
    );
    const connection = openConnection(server);
    serve(server, presenceFrame("online", "online"));

    expect(connection.sent).toEqual([
      { type: "hello", protocol_version: 1, last_seq: 1 },
    ]);
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "5-point match: Alice (White) against Random (Black)",
      }),
    ).toBeVisible();
    expect(screen.getByText("Score: White 0, Black 0, playing to 5")).toBeVisible();
    const players = within(screen.getByRole("list", { name: "Players" }));
    expect(players.getByText("White: Alice (you), online")).toBeVisible();
    expect(players.getByText("Black: Random, online")).toBeVisible();
    expect(screen.getByRole("status", { name: "Connection" })).toHaveTextContent(
      "Connected.",
    );
  });

  it("waits for the first game before showing a board", () => {
    renderRoom(1);

    expect(screen.getByText("The game starts in a moment.")).toBeVisible();
    expect(
      screen.queryByRole("group", { name: "Backgammon board" }),
    ).not.toBeInTheDocument();
  });

  it("shows the board from the server's state, with White at the bottom, and the last event", () => {
    const { server } = renderRoom(3);
    openConnection(server);

    serve(server, eventFrame("event-opening-rolled", 4));

    const board = within(screen.getByRole("group", { name: "Backgammon board" }));
    expect(
      board.getByRole("button", { name: "Point 6: 5 White checkers" }),
    ).toBeVisible();
    expect(board.getByRole("img", { name: /White's dice/ })).toBeInTheDocument();
    expect(screen.getByRole("status", { name: "Last move" })).toHaveTextContent(
      "Opening roll: White 6, Black 1. White moves first.",
    );
  });

  it("offers the actions of a turn, and sends the one chosen with the decision's turn", async () => {
    const { server } = renderRoom(7);
    const connection = openConnection(server);
    serve(server, decisionFrame("decision-turn", 7, "white"));
    const decision = within(screen.getByRole("region", { name: "Your decision" }));

    expect(
      decision.getByText("White to play: roll the dice, or double first."),
    ).toBeVisible();
    expect(decision.getAllByRole("button").map((button) => button.textContent)).toEqual(
      [
        "Roll the dice",
        "Double",
        "Resign a single game",
        "Resign a gammon",
        "Resign a backgammon",
      ],
    );
    await userEvent.click(decision.getByRole("button", { name: "Roll the dice" }));

    expect(connection.sentOfType("roll")).toEqual([
      { type: "roll", cmd_id: FIRST_ID, turn_id: 7 },
    ]);
    expect(decision.getByRole("button", { name: "Double" })).toBeDisabled();
  });

  it("lists the legal plays of a play decision, for now, and submits the one chosen", async () => {
    const { server } = renderRoom(4);
    const connection = openConnection(server);
    serve(server, decisionFrame("decision-play", 4, "white"));
    const plays = within(screen.getByRole("list", { name: "Legal plays" }));

    expect(screen.getByText("White to play: choose a play.")).toBeVisible();
    expect(plays.getByRole("button", { name: "Play 13/7 8/7" })).toBeVisible();
    await userEvent.click(plays.getByRole("button", { name: "Play 24/18 8/7" }));

    expect(connection.sentOfType("submit_play")).toEqual([
      { type: "submit_play", cmd_id: FIRST_ID, turn_id: 4, play_id: 1 },
    ]);
  });

  it.each([
    {
      fixture: "decision-double",
      button: "Drop the double",
      sent: { type: "respond_double", response: "drop" },
    },
    {
      fixture: "decision-resignation",
      button: "Accept the resignation",
      sent: { type: "respond_resign", accept: true },
    },
    {
      fixture: "decision-next-game",
      button: "Start the next game",
      sent: { type: "ready" },
    },
  ])("answers $fixture with $button", async ({ fixture, button, sent }) => {
    const { server } = renderRoom(9);
    const connection = openConnection(server);
    serve(server, decisionFrame(fixture, 9, "white"));

    await userEvent.click(screen.getByRole("button", { name: button }));

    expect(connection.sent.slice(1)).toEqual([
      { ...sent, cmd_id: FIRST_ID, turn_id: 9 },
    ]);
  });

  it("shows a refusal until it is dismissed", async () => {
    const { server } = renderRoom(7);
    openConnection(server);
    serve(server, decisionFrame("decision-turn", 7, "white"));
    await userEvent.click(screen.getByRole("button", { name: "Roll the dice" }));

    serve(server, errorFrame(FIRST_ID, "STALE_TURN", "turn 7 is over"));
    const alert = await screen.findByRole("alert");

    expect(alert).toHaveTextContent(
      "That came too late: the game had already moved on.",
    );
    await userEvent.click(within(alert).getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("says why the server refused the connection", () => {
    const { server } = renderRoom(1);
    const connection = openConnection(server);

    act(() => {
      connection.drop(4404);
    });

    expect(screen.getByRole("alert")).toHaveTextContent(
      "This match does not exist any more: the server may have restarted.",
    );
    expect(
      screen.queryByRole("button", { name: "Reload the page" }),
    ).not.toBeInTheDocument();
  });

  it("offers to reload an outdated page", async () => {
    const { server, onReload } = renderRoom(1);
    const connection = openConnection(server);
    act(() => {
      connection.drop(4426);
    });

    await userEvent.click(screen.getByRole("button", { name: "Reload the page" }));

    expect(onReload).toHaveBeenCalledTimes(1);
  });

  it("says who won the match", () => {
    const { server } = renderRoom(22);
    openConnection(server);

    serve(server, eventFrame("event-match-won", 23));

    expect(screen.getByText("Black won the match, 5 to 0.")).toBeVisible();
    expect(
      screen.queryByRole("region", { name: "Your decision" }),
    ).not.toBeInTheDocument();
  });
});
