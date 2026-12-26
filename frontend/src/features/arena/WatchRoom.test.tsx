import { act, screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import {
  botMatchSnapshot,
  EXHIBITION_ID,
  welcomeFrame,
} from "../../test/arena-fixtures";
import { axeViolations } from "../../test/axe";
import { createTestFeel } from "../../test/game-feel";
import { setPrefersReducedMotion } from "../../test/match-media";
import {
  errorFrame,
  eventFrame,
  presenceFrame,
  type WireSnapshot,
} from "../../test/protocol-frames";
import { renderWithProviders } from "../../test/render-app";
import { createTestWatch } from "../../test/watch-sessions";
import type { BotCatalogue } from "../../shared/match";
import { WatchRoom, type WatchLinks } from "./WatchRoom";

// The view knows no routes: plain anchors stand for the app's links.
const LINKS: WatchLinks = {
  arena: (content) => <a href="/arena">{content}</a>,
  replay: (matchId, content) => <a href={`/matches/${matchId}/replay`}>{content}</a>,
};

interface RoomOptions {
  /** Whether the board animates; updates are instant by default. */
  readonly motion?: boolean;
  /** The bot catalogue, which says which bot comments (BG-69); not loaded by default. */
  readonly bots?: BotCatalogue | null;
}

function renderWatch(
  snapshot: WireSnapshot = botMatchSnapshot(1),
  { motion = false, bots = null }: RoomOptions = {},
) {
  setPrefersReducedMotion(!motion);
  const test = createTestWatch(snapshot);
  const feel = createTestFeel(test.session, test.scheduler, null);
  const onReload = vi.fn<() => void>();
  const view = renderWithProviders(
    <WatchRoom
      session={test.session}
      feel={feel}
      bots={bots}
      onReload={onReload}
      links={LINKS}
    />,
  );
  return { ...test, feel, onReload, view };
}

type Server = ReturnType<typeof renderWatch>["server"];

function openConnection(server: Server) {
  act(() => {
    server.accept();
  });
  return server.last;
}

/** Delivers frames on the newest connection, as the server would. */
function serve(server: Server, ...frames: unknown[]) {
  act(() => {
    for (const frame of frames) {
      server.last.deliver(frame);
    }
  });
}

const connection = () => screen.getByRole("status", { name: "Connection" });
const lastMove = () => screen.getByRole("status", { name: "Last move" });

describe("WatchRoom", () => {
  it("names the match and its players, says that the visitor is watching, and says hello", () => {
    const { server } = renderWatch(botMatchSnapshot(1));

    expect(connection()).toHaveTextContent("Connecting to the match…");
    const socket = openConnection(server);
    serve(
      server,
      welcomeFrame(),
      presenceFrame("online", "online"),
      eventFrame("event-opening-rolled", 2),
    );

    expect(socket.sent).toEqual([{ type: "hello", protocol_version: 2, last_seq: 1 }]);
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "5-point match: Claude Opus 5.5 (White) against TD 1-ply (Black)",
      }),
    ).toBeVisible();
    expect(screen.getByText("Watching")).toBeVisible();
    expect(screen.getByText(/You are watching this match/)).toBeVisible();
    expect(screen.getByText("Score: White 0, Black 0, playing to 5")).toBeVisible();
    const players = within(screen.getByRole("list", { name: "Players" }));
    expect(
      players.getByRole("listitem", { name: "White: Claude Opus 5.5" }),
    ).toHaveTextContent(/^Claude Opus 5\.5White, 167 pips, online$/);
    expect(
      players.getByRole("listitem", { name: "Black: TD 1-ply" }),
    ).not.toHaveTextContent("(you)");
    expect(connection()).toHaveTextContent("Connected: you see the match live.");
    expect(screen.getByRole("link", { name: "The arena" })).toHaveAttribute(
      "href",
      "/arena",
    );
    expect(screen.getByRole("group", { name: "Backgammon board" })).toBeVisible();
  });

  it("has no decision panel, no action bar and no shortcut that acts", async () => {
    const { server } = renderWatch(botMatchSnapshot(1));
    const socket = openConnection(server);
    serve(server, eventFrame("event-dice-rolled", 2));

    expect(screen.queryByRole("region", { name: "Your decision" })).toBeNull();
    for (const name of [/Roll the dice/, /Double/, /Resign/, /Confirm/, /Undo/]) {
      expect(screen.queryByRole("button", { name })).toBeNull();
    }
    expect(screen.queryByRole("textbox")).toBeNull();
    // Every key a player's room reacts to, and a press on every point of the board.
    await userEvent.keyboard("r d u c n {Enter} {Escape}");
    const points = within(
      screen.getByRole("group", { name: "Backgammon board" }),
    ).queryAllByRole("button");
    for (const point of points) {
      await userEvent.click(point);
    }

    expect(socket.sent.every((frame) => frame.type === "hello")).toBe(true);
  });

  it("says each event in a live region and lists it under Moves, in order", () => {
    const { server } = renderWatch(botMatchSnapshot(1));
    openConnection(server);
    expect(lastMove()).toHaveTextContent("Moves appear here as they are played.");
    expect(screen.getByText("No moves yet.")).toBeVisible();

    serve(
      server,
      eventFrame("event-opening-rolled", 2),
      eventFrame("event-dice-rolled", 3),
    );

    expect(lastMove()).toHaveTextContent(/rolled/);
    const moves = within(screen.getByRole("tabpanel", { name: "Moves" })).getAllByRole(
      "listitem",
    );
    expect(moves).toHaveLength(2);
    expect(moves[0]).toHaveTextContent(/^Opening roll/);
    expect(moves[1]).toHaveTextContent(/rolled/);
  });

  it("animates each event in order, and settles when the queue has played", () => {
    const { server, scheduler, feel } = renderWatch(botMatchSnapshot(1), {
      motion: true,
    });
    openConnection(server);

    serve(server, eventFrame("event-dice-rolled", 2));

    expect(feel.animations.store.getState().step).not.toBeNull();
    act(() => {
      scheduler.advance(60_000);
    });
    expect(feel.animations.store.getState().step).toBeNull();
    expect(lastMove()).toHaveTextContent(/rolled/);
  });

  it("shows an event at once when the system asks for reduced motion", () => {
    const { server, feel } = renderWatch(botMatchSnapshot(1), { motion: false });
    openConnection(server);

    serve(server, eventFrame("event-dice-rolled", 2));

    expect(feel.animations.store.getState().step).toBeNull();
    expect(feel.animations.store.getState().match?.game?.dice).not.toBeNull();
  });

  it("shows the presence of each bot", () => {
    const { server } = renderWatch(botMatchSnapshot(1));
    openConnection(server);

    serve(server, presenceFrame("online", "offline"));

    const players = within(screen.getByRole("list", { name: "Players" }));
    expect(
      players.getByRole("listitem", { name: "Black: TD 1-ply" }),
    ).toHaveTextContent("offline");
  });

  it("reconnects after a drop and resumes with the last seq it applied", () => {
    const { server, scheduler } = renderWatch(botMatchSnapshot(1));
    const first = openConnection(server);
    serve(server, eventFrame("event-dice-rolled", 2));

    act(() => {
      first.drop(1006);
    });
    expect(connection()).toHaveTextContent(
      "Connection lost. Reconnecting (attempt 1)…",
    );
    act(() => {
      scheduler.runNext();
    });
    const second = openConnection(server);

    expect(second.sent).toEqual([{ type: "hello", protocol_version: 2, last_seq: 2 }]);
    expect(connection()).toHaveTextContent("Connected");
  });

  it.each([
    {
      code: 4403,
      text: "This match cannot be watched: only matches between two bots, started from the arena, can.",
    },
    {
      code: 4404,
      text: "This match does not exist any more: the server may have restarted.",
    },
    {
      code: 4429,
      text: "Too many people are watching this match, or from your network. Try again in a minute.",
    },
  ])("stops and says why on close code $code", ({ code, text }) => {
    const { server, scheduler } = renderWatch(botMatchSnapshot(1));
    const socket = openConnection(server);

    act(() => {
      socket.drop(code);
    });

    expect(screen.getByRole("alert")).toHaveTextContent(text);
    expect(screen.queryByRole("button", { name: "Reload the page" })).toBeNull();
    expect(scheduler.pending).toEqual([]);
    expect(server.connections).toHaveLength(1);
  });

  it("offers a reload when the page is out of date", async () => {
    const { server, onReload } = renderWatch(botMatchSnapshot(1));
    const socket = openConnection(server);

    act(() => {
      socket.drop(4426);
    });
    await userEvent.click(screen.getByRole("button", { name: "Reload the page" }));

    expect(onReload).toHaveBeenCalledOnce();
  });

  it("shows a refusal as a notice that can be dismissed", async () => {
    const { server } = renderWatch(botMatchSnapshot(1));
    openConnection(server);

    serve(server, errorFrame(null, "FORBIDDEN"));

    expect(screen.getByRole("alert")).toHaveTextContent(
      "You are not allowed to do that.",
    );
    await userEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("says when the match is over, and links its replay", () => {
    const { server } = renderWatch(botMatchSnapshot(1));
    openConnection(server);
    const over = botMatchSnapshot(9);

    serve(server, {
      type: "snapshot",
      commentary: [],
      snapshot: {
        ...over,
        state: {
          ...over.state,
          phase: "match_over",
          winner: "white",
          score: { white: 5, black: 2 },
        },
      },
    });

    expect(screen.getByText(/White won the match, 5 to 2\./)).toBeVisible();
    expect(screen.getByRole("link", { name: "Replay this match" })).toHaveAttribute(
      "href",
      `/matches/${EXHIBITION_ID}/replay`,
    );
  });

  it("shows no outcome while the match is played", () => {
    renderWatch(botMatchSnapshot(1));

    expect(screen.queryByRole("link", { name: "Replay this match" })).toBeNull();
  });

  it("keeps the speed and sound settings within reach", async () => {
    renderWatch(botMatchSnapshot(1));

    await userEvent.click(screen.getByText("Settings"));

    expect(screen.getByRole("group", { name: /speed/i })).toBeVisible();
  });

  it("has no axe violations", async () => {
    const { server, view } = renderWatch(botMatchSnapshot(1));
    openConnection(server);
    serve(
      server,
      welcomeFrame(),
      presenceFrame("online", "online"),
      eventFrame("event-dice-rolled", 2),
    );

    expect(await axeViolations(view.container)).toEqual([]);
  });

  it("has no axe violations when the connection was refused", async () => {
    const { server, view } = renderWatch(botMatchSnapshot(1));
    const socket = openConnection(server);
    act(() => {
      socket.drop(4403);
    });

    expect(await axeViolations(view.container)).toEqual([]);
  });
});
