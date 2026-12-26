import { fireEvent, screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { loadMatchAsGuest, toMatchId } from "../../shared/api";
import { Board } from "../../shared/board";
import { boardViewOf } from "../../shared/match";
import { scoreText } from "../../shared/match-ui";
import { axeViolations } from "../../test/axe";
import {
  guestSessionHandler,
  loadMatchHandler,
  networkErrorHandler,
  refusalHandler,
  replayHandler,
  setupMockApi,
} from "../../test/mock-api";
import { renderWithProviders } from "../../test/render-app";
import {
  FINAL_SNAPSHOT,
  FINISHED_REPLAY,
  RECORDED_MATCH_ID,
  replayInProgress,
} from "../../test/replay-fixtures";
import { type ReplayLinks, ReplayPage } from "./ReplayPage";

const MATCH = toMatchId(RECORDED_MATCH_ID);

// The app builds these with the router's `Link`; the page only asks for them.
const LINKS: ReplayLinks = {
  history: (content) => <a href="/history">{content}</a>,
  room: (matchId, content) => <a href={`/matches/${matchId}`}>{content}</a>,
};

const api = setupMockApi(guestSessionHandler(), replayHandler(FINISHED_REPLAY));

interface HarnessProps {
  readonly initial: number | null;
  readonly onFrame: (frame: number) => void;
}

// The route owns the frame in the URL; the harness plays its part.
function Harness({ initial, onFrame }: HarnessProps) {
  const [frame, setFrame] = useState(initial);
  return (
    <main>
      <ReplayPage
        bots={null}
        matchId={MATCH}
        frame={frame}
        onFrameChange={(next) => {
          onFrame(next);
          setFrame(next);
        }}
        links={LINKS}
      />
    </main>
  );
}

async function renderReplay(initial: number | null = null) {
  const onFrame = vi.fn<(frame: number) => void>();
  const view = renderWithProviders(<Harness initial={initial} onFrame={onFrame} />);
  await screen.findByRole("slider", { name: "Event" });
  return { ...view, onFrame };
}

function announced() {
  return screen.getByRole("status", { name: "Current event" });
}

function slider() {
  return screen.getByRole("slider", { name: "Event" });
}

/** What a board says of itself: the name of each point, the bar, the trays, the dice and the cube. */
function describeBoard(group: HTMLElement): (string | null)[] {
  return Array.from(group.querySelectorAll("button, [role='img']")).map((part) =>
    part.getAttribute("aria-label"),
  );
}

describe("ReplayPage", () => {
  it("shows the match at its first event: the board, the score and the players", async () => {
    await renderReplay();

    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "Replay: 5-point match: Alice (White) against Random (Black)",
      }),
    ).toBeVisible();
    expect(announced()).toHaveTextContent("Event 1 of 23: The match was created.");
    expect(screen.getByText("Score: White 0, Black 0, playing to 5")).toBeVisible();
    expect(screen.getByRole("list", { name: "Players" })).toBeVisible();
    // No game yet: the board is set up for one.
    const board = screen.getByRole("group", { name: "Replay board" });
    expect(
      within(board).getByRole("button", { name: "Point 6: 5 White checkers" }),
    ).toBeVisible();
    expect(screen.getByRole("listitem", { name: "White: Alice" })).toHaveTextContent(
      "Alice (you)",
    );
    expect(slider()).toHaveAttribute("min", "1");
    expect(slider()).toHaveAttribute("max", "23");
    expect(slider()).toHaveValue("1");
    expect(slider()).toHaveAttribute("aria-valuetext", "1 of 23");
  });

  it("draws a board that takes no input", async () => {
    await renderReplay();

    const board = screen.getByRole("group", { name: "Replay board" });

    expect(
      within(board).queryByRole("button", { name: /can move|selected/ }),
    ).toBeNull();
    expect(
      screen.queryByRole("button", { name: /Confirm|Undo|Roll the dice/ }),
    ).toBeNull();
  });

  it("steps one event at a time with the buttons, and says each", async () => {
    const { onFrame } = await renderReplay();

    await userEvent.click(screen.getByRole("button", { name: "Next event" }));
    await userEvent.click(screen.getByRole("button", { name: "Next event" }));

    expect(announced()).toHaveTextContent("Event 3 of 23: Game 1 started.");
    expect(onFrame.mock.calls).toEqual([[2], [3]]);
    expect(slider()).toHaveValue("3");

    await userEvent.click(screen.getByRole("button", { name: "Previous event" }));

    expect(announced()).toHaveTextContent(
      "Event 2 of 23: Opening roll: 4 and 4, a tie. Rolling again.",
    );
  });

  it("steps by turn and by game, and jumps to the ends", async () => {
    await renderReplay();

    await userEvent.click(screen.getByRole("button", { name: "Next turn" }));
    expect(announced()).toHaveTextContent("Event 5 of 23: White played 13/7 8/7.");
    await userEvent.click(screen.getByRole("button", { name: "Next turn" }));
    expect(announced()).toHaveTextContent("Event 11 of 23:");
    await userEvent.click(screen.getByRole("button", { name: "Previous turn" }));
    expect(announced()).toHaveTextContent("Event 5 of 23:");

    await userEvent.click(screen.getByRole("button", { name: "Next game" }));
    expect(announced()).toHaveTextContent(
      "Event 15 of 23: Game 2 started: the Crawford game.",
    );
    await userEvent.click(screen.getByRole("button", { name: "Previous game" }));
    expect(announced()).toHaveTextContent("Event 3 of 23: Game 1 started.");

    await userEvent.click(screen.getByRole("button", { name: "End" }));
    expect(announced()).toHaveTextContent("Event 23 of 23: Black wins the match.");
    await userEvent.click(screen.getByRole("button", { name: "Start" }));
    expect(announced()).toHaveTextContent("Event 1 of 23:");
  });

  it("says that a button has nowhere to go, and keeps the focus on it", async () => {
    await renderReplay();
    const previous = screen.getByRole("button", { name: "Previous event" });

    expect(previous).toHaveAttribute("aria-disabled", "true");
    previous.focus();
    await userEvent.click(previous);
    expect(previous).toHaveFocus();
    expect(announced()).toHaveTextContent("Event 1 of 23:");

    const end = screen.getByRole("button", { name: "End" });
    await userEvent.click(end);
    expect(end).toHaveAttribute("aria-disabled", "true");
    expect(end).toHaveFocus();
    expect(screen.getByRole("button", { name: "Next event" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    expect(screen.getByRole("button", { name: "Next game" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    expect(previous).toHaveAttribute("aria-disabled", "false");
  });

  it("takes the keys from the buttons, the slider and the list of events", async () => {
    await renderReplay();
    const next = screen.getByRole("button", { name: "Next event" });

    next.focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(announced()).toHaveTextContent("Event 2 of 23:");
    await userEvent.keyboard("{Shift>}{ArrowRight}{/Shift}");
    expect(announced()).toHaveTextContent("Event 5 of 23:");
    await userEvent.keyboard("{PageDown}");
    expect(announced()).toHaveTextContent("Event 15 of 23:");
    await userEvent.keyboard("{ArrowLeft}");
    expect(announced()).toHaveTextContent("Event 14 of 23:");
    await userEvent.keyboard("{Shift>}{ArrowLeft}{/Shift}");
    expect(announced()).toHaveTextContent("Event 11 of 23:");
    await userEvent.keyboard("{PageUp}");
    expect(announced()).toHaveTextContent("Event 3 of 23:");
    await userEvent.keyboard("{End}");
    expect(announced()).toHaveTextContent("Event 23 of 23:");
    await userEvent.keyboard("{Home}");
    expect(announced()).toHaveTextContent("Event 1 of 23:");

    slider().focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(announced()).toHaveTextContent("Event 2 of 23:");
    expect(slider()).toHaveValue("2");

    screen.getByRole("button", { name: /^9\. / }).focus();
    await userEvent.keyboard("{ArrowLeft}");
    expect(announced()).toHaveTextContent("Event 1 of 23:");
  });

  it("leaves the arrow keys of the board to the board", async () => {
    await renderReplay();
    const board = screen.getByRole("group", { name: "Replay board" });
    within(board).getAllByRole("button")[0]?.focus();

    await userEvent.keyboard("{ArrowRight}");

    expect(announced()).toHaveTextContent("Event 1 of 23:");
  });

  it("leaves a key with a modifier to the browser", async () => {
    await renderReplay();
    screen.getByRole("button", { name: "Next event" }).focus();

    await userEvent.keyboard("{Alt>}{ArrowRight}{/Alt}");

    expect(announced()).toHaveTextContent("Event 1 of 23:");
  });

  it("reaches any event with the slider", async () => {
    const { onFrame } = await renderReplay();

    fireEvent.change(slider(), { target: { value: "14" } });

    expect(announced()).toHaveTextContent(
      "Event 14 of 23: Black wins a gammon: 4 points.",
    );
    expect(onFrame).toHaveBeenLastCalledWith(14);
    expect(screen.getByText("Score: White 0, Black 4, playing to 5")).toBeVisible();
  });

  it("lists every event, marks the current one, and jumps to the one pressed", async () => {
    await renderReplay();
    const list = screen.getByRole("list", { name: "Events" });

    const items = within(list).getAllByRole("button");
    expect(items).toHaveLength(23);
    expect(items[0]).toHaveAccessibleName("1. The match was created.");
    expect(items[0]).toHaveAttribute("aria-current", "step");

    await userEvent.click(
      within(list).getByRole("button", { name: /^8\. Black rolled 5 and 2\.$/ }),
    );

    expect(announced()).toHaveTextContent("Event 8 of 23: Black rolled 5 and 2.");
    expect(within(list).getByRole("button", { name: /^8\. / })).toHaveAttribute(
      "aria-current",
      "step",
    );
    expect(items[0]).not.toHaveAttribute("aria-current");
  });

  it("draws the dice, the cube, the score and the Crawford badge of each event", async () => {
    await renderReplay();

    await userEvent.click(screen.getByRole("button", { name: /^8\. / }));
    const board = screen.getByRole("group", { name: "Replay board" });
    expect(
      within(board).getByRole("img", { name: "Black's dice: 5 and 2" }),
    ).toBeVisible();
    expect(
      within(board).getByRole("img", { name: "Doubling cube: 2, owned by White" }),
    ).toBeVisible();

    expect(screen.queryByText("Crawford game: no doubling")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /^16\. / }));
    expect(screen.getByText("Crawford game: no doubling")).toBeVisible();
    expect(screen.getByText("Score: White 0, Black 4, playing to 5")).toBeVisible();
  });

  it("counts the pips of the position shown", async () => {
    await renderReplay();

    await userEvent.click(screen.getByRole("button", { name: /^5\. / }));

    // The opening 6-1, 13/7 8/7, takes seven pips off White's 167.
    expect(screen.getByRole("listitem", { name: "White: Alice" })).toHaveTextContent(
      "160 pips",
    );
    expect(screen.getByRole("listitem", { name: "Black: Random" })).toHaveTextContent(
      "167 pips",
    );
  });

  it("opens at the event the URL names", async () => {
    await renderReplay(12);
    expect(announced()).toHaveTextContent("Event 12 of 23:");
  });

  it("opens at the last event when the URL names a later one", async () => {
    await renderReplay(99);
    expect(announced()).toHaveTextContent("Event 23 of 23:");
    expect(slider()).toHaveValue("23");
  });

  it("links back to the history", async () => {
    await renderReplay();

    expect(screen.getByRole("link", { name: "Match history" })).toHaveAttribute(
      "href",
      "/history",
    );
  });

  it("explains the keys in a disclosure, and each button names its key", async () => {
    await renderReplay();

    expect(screen.getByText("Keyboard shortcuts")).toBeVisible();
    expect(screen.getByRole("button", { name: "Next turn" })).toHaveAttribute(
      "aria-keyshortcuts",
      "Shift+ArrowRight",
    );
    expect(screen.getByRole("button", { name: "Start" })).toHaveAttribute(
      "aria-keyshortcuts",
      "Home",
    );
  });

  it("shows a match in progress as far as it goes, with a link to its game room", async () => {
    api.server.use(replayHandler(replayInProgress(9)));
    await renderReplay();

    expect(slider()).toHaveAttribute("max", "9");
    expect(screen.getByText(/still being played/)).toBeVisible();
    expect(screen.getByRole("link", { name: "Go to its game room" })).toHaveAttribute(
      "href",
      `/matches/${RECORDED_MATCH_ID}`,
    );
  });

  it("does not offer the game room of a finished match", async () => {
    await renderReplay();

    expect(screen.queryByText(/still being played/)).toBeNull();
    expect(screen.queryByRole("link", { name: /game room/ })).toBeNull();
  });

  it("ends on the board of the match's final snapshot", async () => {
    api.server.use(loadMatchHandler(FINAL_SNAPSHOT));
    const { queryClient, api: client } = await renderReplay();
    await userEvent.click(screen.getByRole("button", { name: "End" }));
    const replayed = describeBoard(screen.getByRole("group", { name: "Replay board" }));

    // The match as GET /api/v1/matches/{id} serves it, drawn by a board of its own.
    const { value: snapshot } = await loadMatchAsGuest(queryClient, client, MATCH);
    const { game } = snapshot.state;
    expect(game).not.toBeNull();
    if (game === null) {
      return;
    }
    renderWithProviders(
      <Board view={boardViewOf(game)} viewer="white" label="Snapshot board" />,
    );
    const fromSnapshot = describeBoard(
      screen.getByRole("group", { name: "Snapshot board" }),
    );

    expect(snapshot.seq).toBe(FINISHED_REPLAY.version);
    expect(announced()).toHaveTextContent(`Event ${String(snapshot.seq)} of 23:`);
    expect(replayed.length).toBeGreaterThanOrEqual(27);
    expect(replayed).toEqual(fromSnapshot);
    expect(screen.getByText(scoreText(snapshot.state))).toBeVisible();
  });

  it("shows how the replay failed, and tries again", async () => {
    api.server.use(networkErrorHandler("get", "/api/v1/matches/:matchId/replay"));
    renderWithProviders(<Harness initial={null} onFrame={vi.fn()} />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Can't reach the server.",
    );
    api.server.use(replayHandler(FINISHED_REPLAY));
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));

    expect(await screen.findByRole("slider", { name: "Event" })).toBeVisible();
  });

  it.each([
    { status: 403, code: "FORBIDDEN", text: "not played in this browser" },
    { status: 404, code: "NOT_FOUND", text: "No such match" },
  ] as const)(
    "says so when the server answers $code",
    async ({ status, code, text }) => {
      api.server.use(
        refusalHandler("get", "/api/v1/matches/:matchId/replay", status, code),
      );
      renderWithProviders(<Harness initial={null} onFrame={vi.fn()} />);

      expect(await screen.findByRole("alert")).toHaveTextContent(new RegExp(text));
      expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
      expect(screen.getByRole("link", { name: "Match history" })).toBeVisible();
    },
  );

  it("says that it is loading until the frames are there", async () => {
    renderWithProviders(<Harness initial={null} onFrame={vi.fn()} />);

    expect(screen.getByRole("status")).toHaveTextContent("Loading the replay…");
    await screen.findByRole("slider", { name: "Event" });
  });

  it("has no accessibility violation", async () => {
    const { container } = await renderReplay();
    await userEvent.click(screen.getByRole("button", { name: /^8\. / }));

    expect(await axeViolations(container)).toEqual([]);
  });
});
