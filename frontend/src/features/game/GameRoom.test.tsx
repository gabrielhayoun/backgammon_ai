import { act, fireEvent, screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { BoardGeometry, centerOf, targetRect, toPointNumber } from "../../domain/board";
import { type BotCatalogue, toUser } from "../../shared/match";
import {
  type KeyValueStorage,
  PREFERENCES_STORAGE_KEY,
} from "../../shared/preferences";
import { createTestFeel } from "../../test/game-feel";
import { createTestSession } from "../../test/game-sessions";
import { MemoryStorage } from "../../test/memory-storage";
import { setPrefersReducedMotion } from "../../test/match-media";
import {
  decisionFrame,
  errorFrame,
  eventFrame,
  graphPlayFrame,
  graphRollFrame,
  GUEST_ALICE,
  hotSeatSnapshot,
  newMatchSnapshot,
  presenceFrame,
  type WireSnapshot,
} from "../../test/protocol-frames";
import { renderWithProviders } from "../../test/render-app";
import { GameRoom } from "./GameRoom";

const ALICE = toUser(GUEST_ALICE);
const FIRST_ID = "01a2a7ec-2200-7000-8000-000000000000";

interface RoomOptions {
  /** Whether the board animates (BG-28); updates are instant by default. */
  readonly motion?: boolean;
  readonly storage?: KeyValueStorage | null;
  /** The bot catalogue, which says which bot comments (BG-69); not loaded by default. */
  readonly bots?: BotCatalogue | null;
}

function renderRoom(
  seq = 1,
  snapshot: WireSnapshot = newMatchSnapshot(seq),
  { motion = false, storage = null, bots = null }: RoomOptions = {},
) {
  setPrefersReducedMotion(!motion);
  const test = createTestSession(snapshot);
  const feel = createTestFeel(test.session, test.scheduler, ALICE.id, storage);
  const onReload = vi.fn<() => void>();
  renderWithProviders(
    <GameRoom
      session={test.session}
      feel={feel}
      me={ALICE}
      bots={bots}
      onReload={onReload}
    />,
  );
  return { ...test, feel, onReload };
}

type Server = ReturnType<typeof renderRoom>["server"];

/** Delivers frames on the room's connection, as the server would. */
function serve(server: Server, ...frames: unknown[]) {
  const connection = server.connections.at(-1);
  act(() => {
    for (const frame of frames) {
      connection?.deliver(frame);
    }
  });
  return connection;
}

function openConnection(server: Server) {
  act(() => {
    server.accept();
  });
  return server.last;
}

/** Opens the room on the opening 6-1, White to play (turn 4). */
function openingPlay() {
  const room = renderRoom(3);
  const connection = openConnection(room.server);
  serve(
    room.server,
    eventFrame("event-opening-rolled", 4),
    decisionFrame("decision-play", 4, "white"),
  );
  return { ...room, connection };
}

/** Opens the room on a graph fixture's roll, its roller to play (turn 8). */
function fixturePlay(graphId: string, snapshot?: WireSnapshot) {
  const room = renderRoom(7, snapshot);
  const connection = openConnection(room.server);
  serve(room.server, graphRollFrame(graphId, 8), graphPlayFrame(graphId, 8));
  return { ...room, connection };
}

const board = () => within(screen.getByRole("group", { name: "Backgammon board" }));
const decision = () => within(screen.getByRole("region", { name: "Your decision" }));
const announced = () => screen.getByRole("status", { name: "Move input" });
const point = (name: RegExp | string) => board().getByRole("button", { name });

describe("GameRoom", () => {
  it("connects, says hello with its seq, and names the match and its players", () => {
    const { server } = renderRoom(1);

    expect(screen.getByRole("status", { name: "Connection" })).toHaveTextContent(
      "Connecting to the match…",
    );
    const connection = openConnection(server);
    serve(server, presenceFrame("online", "offline"));

    expect(connection.sent).toEqual([
      { type: "hello", protocol_version: 2, last_seq: 1 },
    ]);
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "5-point match: Alice (White) against Random (Black)",
      }),
    ).toBeVisible();
    expect(screen.getByText("Score: White 0, Black 0, playing to 5")).toBeVisible();
    const players = within(screen.getByRole("list", { name: "Players" }));
    expect(players.getByRole("listitem", { name: "White: Alice" })).toHaveTextContent(
      "Alice (you)White, online",
    );
    expect(players.getByRole("listitem", { name: "Black: Random" })).toHaveTextContent(
      "RandomBlack, offline",
    );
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

  it("shows the board from the server's state, the pip counts and the last event", () => {
    const { server } = renderRoom(3);
    openConnection(server);

    serve(server, eventFrame("event-opening-rolled", 4));

    expect(point("Point 6: 5 White checkers")).toBeVisible();
    expect(board().getByRole("img", { name: /White's dice/ })).toBeInTheDocument();
    expect(screen.getByRole("listitem", { name: "White: Alice" })).toHaveTextContent(
      "167 pips",
    );
    expect(screen.getByRole("status", { name: "Last move" })).toHaveTextContent(
      "Opening roll: White 6, Black 1. White moves first.",
    );
  });

  it("offers the actions of a turn, and sends the one chosen with the decision's turn", async () => {
    const { server } = renderRoom(7);
    const connection = openConnection(server);
    serve(server, decisionFrame("decision-turn", 7, "white"));

    expect(
      decision().getByText("White to play: roll the dice, or double first."),
    ).toBeVisible();
    expect(
      decision()
        .getAllByRole("button")
        .map((button) => button.textContent),
    ).toEqual(["Roll the dice", "Double", "Resign"]);
    await userEvent.click(decision().getByRole("button", { name: "Roll the dice" }));

    expect(connection.sentOfType("roll")).toEqual([
      { type: "roll", cmd_id: FIRST_ID, turn_id: 7 },
    ]);
    expect(decision().getByRole("button", { name: "Double" })).toBeDisabled();
  });

  it("offers resigning at three levels behind one button", async () => {
    const { server } = renderRoom(7);
    const connection = openConnection(server);
    serve(server, decisionFrame("decision-turn", 7, "white"));
    const resign = decision().getByRole("button", { name: "Resign" });

    expect(resign).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(resign);
    expect(resign).toHaveAttribute("aria-expanded", "true");
    await userEvent.click(decision().getByRole("button", { name: "Resign a gammon" }));

    expect(connection.sentOfType("offer_resign")).toEqual([
      { type: "offer_resign", cmd_id: FIRST_ID, turn_id: 7, level: "gammon" },
    ]);
  });

  it("plays a turn by clicks, and sends the leaf's play id only on confirm", async () => {
    const { connection } = openingPlay();

    expect(
      decision().getByText("White to play: move the checkers, then confirm the play."),
    ).toBeVisible();
    expect(decision().getByText("To play: 6 and 1.")).toBeVisible();
    await userEvent.click(point("Point 13: 5 White checkers, can move"));
    expect(announced()).toHaveTextContent(
      "Point 13 picked up: it can go to point 7 or point 6.",
    );
    expect(point("Point 7: empty, highlighted")).toBeVisible();
    await userEvent.click(point("Point 7: empty, highlighted"));
    await userEvent.click(point(/^Point 8: 3 White checkers/));
    await userEvent.click(point(/^Point 7: 1 White checker.*highlighted$/));

    expect(point(/^Point 7: 2 White checkers/)).toBeVisible();
    expect(announced()).toHaveTextContent(
      "Moved 8/7. The play is complete: confirm it, or undo.",
    );
    expect(connection.sentOfType("submit_play")).toEqual([]);
    await userEvent.click(decision().getByRole("button", { name: "Confirm the play" }));

    expect(connection.sentOfType("submit_play")).toEqual([
      { type: "submit_play", cmd_id: FIRST_ID, turn_id: 4, play_id: 5 },
    ]);
    expect(decision().getByRole("button", { name: "Undo" })).toBeDisabled();
  });

  it("undoes moves on the board, without asking the server", async () => {
    const { connection } = openingPlay();
    const undo = decision().getByRole("button", { name: "Undo" });

    expect(undo).toBeDisabled();
    await userEvent.click(point(/^Point 13/));
    await userEvent.click(point(/^Point 6: 5 White checkers.*highlighted$/));
    expect(point(/^Point 13: 4 White checkers/)).toBeVisible();
    await userEvent.click(undo);

    expect(point(/^Point 13: 5 White checkers/)).toBeVisible();
    expect(announced()).toHaveTextContent("Undone: 13/7 7/6. To play: 6 and 1.");
    expect(connection.sent).toHaveLength(1);
  });

  it("plays a whole turn from the keyboard, with announcements and shortcuts", async () => {
    const { connection } = openingPlay();

    const fromTwelveToSeven =
      "{ArrowRight}{ArrowRight}{ArrowRight}{ArrowRight}{ArrowRight}";
    // Tab into the board, then up to point 24 and along the top row to point 13.
    await userEvent.tab();
    expect(point("Point 1: 2 Black checkers")).toHaveFocus();
    await userEvent.keyboard("{ArrowUp}{Home}");
    expect(point(/^Point 13/)).toHaveFocus();
    await userEvent.keyboard("{Enter}");
    expect(announced()).toHaveTextContent("Point 13 picked up");
    // Down to point 12, then right to point 7.
    await userEvent.keyboard(`{ArrowDown}${fromTwelveToSeven}`);
    expect(point(/^Point 7/)).toHaveFocus();
    await userEvent.keyboard("{Enter}");
    expect(announced()).toHaveTextContent("Moved 13/7. To play: 1.");
    await userEvent.keyboard("u");
    expect(announced()).toHaveTextContent("Undone: 13/7.");
    await userEvent.keyboard("{ArrowLeft}{Enter}{ArrowRight}{Enter}");
    expect(announced()).toHaveTextContent("Moved 8/7. To play: 6.");
    // Back along the bottom row to point 12, up to 13, and 13/7 again.
    await userEvent.keyboard(
      "{ArrowLeft}{ArrowLeft}{ArrowLeft}{ArrowLeft}{ArrowLeft}{ArrowUp}",
    );
    await userEvent.keyboard(`{Enter}{ArrowDown}${fromTwelveToSeven}{Enter}`);
    await userEvent.keyboard("c");

    expect(connection.sentOfType("submit_play")).toEqual([
      { type: "submit_play", cmd_id: FIRST_ID, turn_id: 4, play_id: 5 },
    ]);
  });

  it("drags a checker to a destination", () => {
    openingPlay();
    const group = screen.getByRole("group", { name: "Backgammon board" });
    const geometry = new BoardGeometry(1, { viewer: "white", homeSide: "right" });
    // jsdom lays nothing out: the board gets a size, 40 pixels per checker.
    vi.spyOn(group, "getBoundingClientRect").mockReturnValue(
      DOMRect.fromRect({ width: geometry.width * 40, height: geometry.height * 40 }),
    );
    const at = (value: number) => {
      const center = centerOf(
        targetRect(geometry, { kind: "point", point: toPointNumber(value) }),
      );
      return { clientX: center.x * 40, clientY: center.y * 40 };
    };
    const source = point(/^Point 13/);

    fireEvent.pointerDown(source, { pointerId: 1, button: 0, ...at(13) });
    fireEvent.pointerMove(source, { pointerId: 1, ...at(7) });
    expect(announced()).toHaveTextContent("Point 13 picked up");
    fireEvent.pointerUp(source, { pointerId: 1, ...at(7) });

    expect(announced()).toHaveTextContent("Moved 13/7. To play: 1.");
  });

  it("focuses the typed moves with N, and puts a checker back with Escape", async () => {
    openingPlay();

    await userEvent.click(point(/^Point 13/));
    await userEvent.keyboard("{Escape}");
    expect(announced()).toHaveTextContent("Checker put back.");
    await userEvent.keyboard("n");

    expect(decision().getByRole("textbox", { name: "Type moves" })).toHaveFocus();
    expect(decision().getByRole("textbox", { name: "Type moves" })).toHaveValue("");
  });

  it("cancels a choice of route", async () => {
    fixturePlay("hit-or-not");
    await userEvent.click(point(/^Point 13/));
    await userEvent.click(point(/^Point 7: .*highlighted$/));

    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));

    expect(announced()).toHaveTextContent("Point 13 picked up");
    // The focus goes back to the point pressed before the choice opened.
    expect(point(/^Point 7: .*highlighted$/)).toHaveFocus();
  });

  it("rolls, doubles and opens the resign levels from the keyboard", async () => {
    const { server } = renderRoom(7);
    const connection = openConnection(server);
    serve(server, decisionFrame("decision-turn", 7, "white"));

    await userEvent.keyboard("q");
    expect(
      decision().getByRole("button", { name: "Resign a single game" }),
    ).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    expect(decision().getByRole("button", { name: "Resign" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
    await userEvent.keyboard("r");

    expect(connection.sentOfType("roll")).toHaveLength(1);
  });

  it("plays typed moves, and says why it refuses others", async () => {
    const { connection } = openingPlay();
    const field = decision().getByRole("textbox", { name: "Type moves" });

    await userEvent.type(field, "13/12{Enter}");
    expect(decision().getByRole("alert")).toHaveTextContent(
      "13/12 cannot be played now.",
    );
    await userEvent.clear(field);
    await userEvent.type(field, "8/7 13/7{Enter}");

    expect(field).toHaveValue("");
    expect(announced()).toHaveTextContent("Moved 8/7 13/7.");
    await userEvent.click(decision().getByRole("button", { name: "Confirm the play" }));
    expect(connection.sentOfType("submit_play")).toEqual([
      { type: "submit_play", cmd_id: FIRST_ID, turn_id: 4, play_id: 5 },
    ]);
  });

  it("asks which way to go when the routes end differently", async () => {
    fixturePlay("hit-or-not");

    await userEvent.click(point(/^Point 13/));
    await userEvent.click(point(/^Point 7: .*highlighted$/));
    const choice = within(
      screen.getByRole("group", {
        name: "Choose how to move from point 13 to point 7",
      }),
    );
    expect(
      choice.getByRole("button", { name: "13/9*/7, using 4 and 2" }),
    ).toHaveFocus();
    await userEvent.click(
      choice.getByRole("button", { name: "13/11/7, using 2 and 4" }),
    );

    expect(announced()).toHaveTextContent("Moved 13/11 11/7.");
    expect(
      screen.queryByRole("group", { name: /^Choose how to move/ }),
    ).not.toBeInTheDocument();
  });

  it("plays forced moves by itself, and waits for the confirm", async () => {
    const { connection } = fixturePlay("maximum-dice-avoid-the-dead-end");

    expect(announced()).toHaveTextContent(
      "Forced: 13/8 9/3. The play is complete: confirm it, or undo.",
    );
    expect(decision().getByRole("button", { name: "Undo" })).toBeDisabled();
    await userEvent.click(decision().getByRole("button", { name: "Confirm the play" }));

    expect(connection.sentOfType("submit_play")).toEqual([
      { type: "submit_play", cmd_id: FIRST_ID, turn_id: 8, play_id: 0 },
    ]);
  });

  it("turns the board to the side that plays, in hot-seat", async () => {
    const { connection } = fixturePlay(
      "black-bar-enter-with-a-hit",
      hotSeatSnapshot(7),
    );

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("in hot-seat");
    expect(screen.getByRole("listitem", { name: "Black: Alice" })).toHaveTextContent(
      "Alice (you)",
    );
    await userEvent.click(point(/^Bar: .*can move$/));
    await userEvent.click(point(/^Point 21: .*highlighted$/));
    expect(announced()).toHaveTextContent("Moved bar/21*. Forced: 21/20.");
    await userEvent.click(decision().getByRole("button", { name: "Confirm the play" }));

    expect(connection.sentOfType("submit_play")).toEqual([
      { type: "submit_play", cmd_id: FIRST_ID, turn_id: 8, play_id: 0 },
    ]);
  });

  it("lists the moves of the match in its tab, and shows the Crawford badge", () => {
    const { server } = renderRoom(3);
    openConnection(server);
    const crawford = eventFrame("event-opening-rolled", 4);

    serve(server, { ...crawford, state: { ...crawford.state, crawford: "crawford" } });

    expect(screen.getByRole("tab", { name: "Moves", selected: true })).toBeVisible();
    const moves = within(screen.getByRole("tabpanel", { name: "Moves" }));
    expect(moves.getByRole("listitem")).toHaveTextContent(
      "Opening roll: White 6, Black 1. White moves first.",
    );
    expect(screen.getByText("Crawford game: no doubling")).toBeVisible();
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

/** Random's play 13/8 13/11 after its 5-2 (Black's 13 point is White's 12). */
function randomPlay(seq: number) {
  const frame = eventFrame("event-play-made", seq);
  return {
    ...frame,
    event: {
      type: "play_made",
      side: "black",
      moves: [
        { from: 13, to: 8, die: 5, hit: false },
        { from: 13, to: 11, die: 2, hit: false },
      ],
    },
  };
}

/** An in-memory `localStorage` (Z303). */
describe("GameRoom's animations and sounds (BG-28)", () => {
  it("plays the opponent's roll and play step by step, and waits for them", () => {
    const { server, scheduler, feel } = renderRoom(7, undefined, { motion: true });
    openConnection(server);
    const advance = (ms: number) => {
      act(() => {
        scheduler.advance(ms);
      });
    };

    serve(server, eventFrame("event-dice-rolled", 8), randomPlay(9));
    serve(server, decisionFrame("decision-turn", 9, "white"));

    expect(
      board().getByRole("img", { name: "Black's dice: 5 and 2" }),
    ).toBeInTheDocument();
    expect(decision().getByRole("button", { name: "Roll the dice" })).toBeDisabled();
    advance(400);
    expect(point("Point 12: 4 Black checkers")).toBeVisible();
    advance(220);
    expect(point("Point 12: 3 Black checkers")).toBeVisible();
    expect(point("Point 14: 1 Black checker")).toBeVisible();
    advance(220);

    // The session's state: the server's, whatever the steps drew.
    expect(point("Point 12: 5 Black checkers")).toBeVisible();
    expect(decision().getByRole("button", { name: "Roll the dice" })).toBeEnabled();
    expect(feel.audio.started).toEqual([
      ...["noise", "noise", "noise", "noise"],
      ...["oscillator", "noise"],
      ...["oscillator", "noise"],
    ]);
  });

  it("shows each state at once with reduced motion", () => {
    const { server, scheduler } = renderRoom(7);
    openConnection(server);

    serve(server, eventFrame("event-dice-rolled", 8), randomPlay(9));

    expect(point("Point 12: 5 Black checkers")).toBeVisible();
    expect(scheduler.pending).toEqual([]);
  });

  it("keeps the speed and the sound in its settings", async () => {
    const storage = new MemoryStorage();
    const { server, scheduler, feel } = renderRoom(7, undefined, {
      motion: true,
      storage,
    });
    openConnection(server);

    await userEvent.click(screen.getByText("Settings"));
    await userEvent.click(screen.getByRole("radio", { name: "Fast" }));
    await userEvent.click(screen.getByRole("checkbox", { name: "Sound effects" }));

    expect(JSON.parse(storage.items.get(PREFERENCES_STORAGE_KEY) ?? "")).toMatchObject({
      speed: "fast",
      sound: false,
    });
    serve(server, eventFrame("event-dice-rolled", 8));
    expect(scheduler.pending).toEqual([200]);
    expect(feel.audio.started).toEqual([]);
  });
});
