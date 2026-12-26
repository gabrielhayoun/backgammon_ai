import { act, screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { claudeCatalogue } from "../../test/bot-catalogue";
import { axeViolations } from "../../test/axe";
import {
  CLAUDE,
  commentedEvent,
  commentedSnapshot,
  matchAgainst,
  noticeLine,
  wireLine,
} from "../../test/commentary";
import { createTestFeel } from "../../test/game-feel";
import { createTestSession } from "../../test/game-sessions";
import { setPrefersReducedMotion } from "../../test/match-media";
import {
  GUEST_ALICE,
  hotSeatSnapshot,
  type WireSnapshot,
} from "../../test/protocol-frames";
import { renderWithProviders } from "../../test/render-app";
import { type BotCatalogue, toBotCatalogue, toUser } from "../../shared/match";
import { GameRoom } from "./GameRoom";

const ALICE = toUser(GUEST_ALICE);
const BOTS = toBotCatalogue(claudeCatalogue());
const TD_ZERO = { id: "bot-td-0ply", display_name: "TD 0-ply", kind: "bot" } as const;
const RANDOM = { id: "bot-random", display_name: "Random", kind: "bot" } as const;

function renderRoom(snapshot: WireSnapshot, bots: BotCatalogue | null = BOTS) {
  setPrefersReducedMotion(true);
  const test = createTestSession(snapshot);
  const feel = createTestFeel(test.session, test.scheduler, ALICE.id);
  const view = renderWithProviders(
    <GameRoom
      session={test.session}
      feel={feel}
      me={ALICE}
      bots={bots}
      onReload={vi.fn<() => void>()}
    />,
  );
  act(() => {
    test.server.accept();
  });
  const serve = (...frames: unknown[]) => {
    act(() => {
      for (const frame of frames) {
        test.server.last.deliver(frame);
      }
    });
  };
  return { ...test, ...view, feel, serve };
}

const tab = (name: string) => screen.getByRole("tab", { name });
const announcements = () =>
  screen.getByRole("status", { name: "Commentary announcements" });

describe("GameRoom against a bot that comments (Claude's frames)", () => {
  it("shows the Commentary tab first, with each line's author, kind and text, in event order", () => {
    const { serve } = renderRoom(matchAgainst(CLAUDE));

    serve(
      commentedEvent(2, wireLine(2, { text: "Splitting my back checkers." })),
      commentedEvent(3, wireLine(3, { text: "Hitting loose is worth it." })),
    );

    expect(tab("Commentary")).toHaveAttribute("aria-selected", "true");
    const lines = within(screen.getByRole("list", { name: "Commentary" })).getAllByRole(
      "listitem",
    );
    expect(lines.map((line) => line.textContent)).toEqual([
      "Claude Opus 5.5 (Black)CommentSplitting my back checkers.",
      "Claude Opus 5.5 (Black)CommentHitting loose is worth it.",
    ]);
  });

  it("says before the first line what to expect from Claude", () => {
    renderRoom(matchAgainst(CLAUDE));

    expect(
      screen.getByText(
        "Nothing has been said yet. Claude Opus 5.5 comments after each play.",
      ),
    ).toBeVisible();
  });

  it("shows markup in a comment as the characters it is, never as markup", () => {
    const { serve, container } = renderRoom(matchAgainst(CLAUDE));
    const text = '<img src=x onerror="alert(1)"> <b>bold</b> **x**';

    serve(commentedEvent(2, wireLine(2, { text })));

    expect(screen.getByText(text)).toBeVisible();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
  });

  it("wraps a long unbroken line instead of overflowing it", () => {
    const { serve } = renderRoom(matchAgainst(CLAUDE));
    const long = "x".repeat(199);

    serve(commentedEvent(2, wireLine(2, { text: long })));

    expect(screen.getByText(long)).toHaveClass("[overflow-wrap:anywhere]");
  });

  it("keeps a line once and in order after a snapshot and a repeated event", () => {
    const { serve } = renderRoom(matchAgainst(CLAUDE));

    serve(
      commentedEvent(2, wireLine(2)),
      commentedSnapshot(9, wireLine(2), wireLine(6), wireLine(9)),
      commentedEvent(10, wireLine(10)),
      commentedSnapshot(10, wireLine(9), wireLine(10)),
    );

    const lines = within(screen.getByRole("list", { name: "Commentary" })).getAllByRole(
      "listitem",
    );
    expect(
      lines.map((line) => line.querySelector("p:last-child")?.textContent),
    ).toEqual([
      "Comment on event 2.",
      "Comment on event 6.",
      "Comment on event 9.",
      "Comment on event 10.",
    ]);
  });

  it("is axe clean, on the Commentary tab and on the Moves tab", async () => {
    const { serve, container } = renderRoom(matchAgainst(CLAUDE));
    serve(commentedEvent(2, wireLine(2)), commentedEvent(3, noticeLine(3)));

    expect(await axeViolations(container)).toEqual([]);

    await userEvent.click(tab("Moves"));
    expect(await axeViolations(container)).toEqual([]);
  });
});

describe("GameRoom against a bot that analyses", () => {
  const snapshot = () => matchAgainst(TD_ZERO);
  const analysis = (seq: number) =>
    wireLine(seq, {
      author: TD_ZERO.id,
      kind: "analysis",
      text: "TD 0-ply: wins 61%, gammon 18%",
    });

  it("keeps Moves first, and lists the analysis lines on the Commentary tab", async () => {
    const { serve } = renderRoom(snapshot());
    serve(commentedEvent(2, analysis(2)));

    expect(tab("Moves")).toHaveAttribute("aria-selected", "true");
    await userEvent.click(tab("Commentary"));

    const [line] = within(
      screen.getByRole("list", { name: "Commentary" }),
    ).getAllByRole("listitem");
    expect(line).toHaveTextContent(
      "TD 0-ply (Black)AnalysisTD 0-ply: wins 61%, gammon 18%",
    );
  });

  it("says what to expect before the first analysis", async () => {
    renderRoom(snapshot());

    await userEvent.click(tab("Commentary"));

    expect(
      screen.getByText(
        "Nothing has been said yet. TD 0-ply says its chances after each play.",
      ),
    ).toBeVisible();
  });
});

describe("GameRoom against a bot that says nothing", () => {
  it("says so on the Commentary tab", async () => {
    renderRoom(matchAgainst(RANDOM));

    await userEvent.click(tab("Commentary"));

    expect(screen.getByText("Random does not comment on its plays.")).toBeVisible();
    expect(screen.queryByRole("list", { name: "Commentary" })).not.toBeInTheDocument();
    expect(screen.queryByText(/Nothing has been said yet/)).not.toBeInTheDocument();
  });
});

describe("GameRoom with a bot the catalogue does not say", () => {
  it("makes no claim before the catalogue has loaded, or about a bot it does not list", async () => {
    renderRoom(matchAgainst(CLAUDE), null);

    await userEvent.click(tab("Commentary"));

    expect(screen.getByText("Nothing has been said yet.")).toBeVisible();
    expect(screen.queryByText(/does not comment/)).not.toBeInTheDocument();
  });

  it("still shows the lines it receives", async () => {
    const { serve } = renderRoom(matchAgainst(CLAUDE), null);
    serve(commentedEvent(2, wireLine(2)));

    await userEvent.click(tab("Commentary"));

    expect(screen.getByText("Comment on event 2.")).toBeVisible();
  });
});

describe("GameRoom in hot-seat", () => {
  it("has no Commentary tab", () => {
    renderRoom(hotSeatSnapshot());

    expect(screen.getByRole("tab", { name: "Moves" })).toBeVisible();
    expect(screen.queryByRole("tab", { name: "Commentary" })).not.toBeInTheDocument();
  });
});

describe("GameRoom when the seat falls back to the heuristic bot", () => {
  it("shows the notice in the panel and, in words, in the connection area", () => {
    const { serve } = renderRoom(matchAgainst(CLAUDE));

    serve(commentedEvent(2, noticeLine(2)));

    const notices = within(screen.getByRole("list", { name: "Bot notices" }));
    expect(notices.getByText(/^Black: Claude Opus 5\.5 is resting/)).toBeVisible();
    const lines = within(screen.getByRole("list", { name: "Commentary" })).getAllByRole(
      "listitem",
    );
    expect(lines).toHaveLength(1);
    expect(lines[0]).toHaveTextContent("Claude Opus 5.5 (Black)Notice");
  });

  it("shows no notice when no seat fell back", () => {
    const { serve } = renderRoom(matchAgainst(CLAUDE));

    serve(commentedEvent(2, wireLine(2)));

    expect(screen.queryByRole("list", { name: "Bot notices" })).not.toBeInTheDocument();
  });
});

describe("GameRoom's tabs", () => {
  it("move with the arrow keys, Home and End, and the selected tab has the only tab stop", async () => {
    renderRoom(matchAgainst(RANDOM));
    const user = userEvent.setup();

    tab("Moves").focus();
    await user.keyboard("{ArrowRight}");
    expect(tab("Commentary")).toHaveFocus();
    expect(tab("Commentary")).toHaveAttribute("aria-selected", "true");
    expect(tab("Moves")).toHaveAttribute("tabindex", "-1");

    await user.keyboard("{ArrowRight}");
    expect(tab("Moves")).toHaveFocus();

    await user.keyboard("{ArrowLeft}");
    expect(tab("Commentary")).toHaveFocus();

    await user.keyboard("{Home}");
    expect(tab("Moves")).toHaveFocus();
    expect(tab("Moves")).toHaveAttribute("aria-selected", "true");

    await user.keyboard("{End}");
    expect(tab("Commentary")).toHaveFocus();
  });

  it("label their panel, and the guest's choice holds when lines arrive", async () => {
    const { serve } = renderRoom(matchAgainst(CLAUDE));
    await userEvent.click(tab("Moves"));

    serve(commentedEvent(2, wireLine(2)));

    expect(tab("Moves")).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel", { name: "Moves" })).toBeVisible();
  });
});

describe("GameRoom keeps the newest line in view", () => {
  let scrollHeight: PropertyDescriptor | undefined;
  beforeEach(() => {
    scrollHeight = Object.getOwnPropertyDescriptor(
      HTMLElement.prototype,
      "scrollHeight",
    );
    Object.defineProperty(HTMLElement.prototype, "scrollHeight", {
      configurable: true,
      get: () => 640,
    });
  });
  afterEach(() => {
    if (scrollHeight !== undefined) {
      Object.defineProperty(HTMLElement.prototype, "scrollHeight", scrollHeight);
    }
  });

  it("scrolls the panel to its end without taking the focus", async () => {
    const { serve } = renderRoom(matchAgainst(CLAUDE));
    const panel = screen.getByRole("tabpanel", { name: "Commentary" });
    const before = tab("Moves");
    before.focus();

    serve(commentedEvent(2, wireLine(2)));

    expect(panel.scrollTop).toBe(640);
    expect(before).toHaveFocus();
    await Promise.resolve();
  });
});

describe("GameRoom's announcements of commentary", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  const settle = (ms = 0) => {
    act(() => {
      vi.advanceTimersByTime(ms);
    });
  };

  it("announces a new line politely, and not the line it did not see arrive", () => {
    const { serve } = renderRoom(matchAgainst(CLAUDE));
    expect(announcements()).toHaveAttribute("aria-live", "polite");
    expect(announcements()).toBeEmptyDOMElement();

    serve(commentedEvent(2, wireLine(2, { text: "Hitting loose." })));
    settle();

    expect(announcements()).toHaveTextContent(
      "Claude Opus 5.5, comment: Hitting loose.",
    );
  });

  it("announces a fast bot's lines once in a while, summed up", () => {
    const { serve } = renderRoom(matchAgainst(CLAUDE));
    serve(commentedEvent(2, wireLine(2, { text: "one" })));
    settle();

    for (const seq of [3, 4, 5, 6]) {
      serve(commentedEvent(seq, wireLine(seq, { text: `line ${String(seq)}` })));
      settle(500);
    }
    expect(announcements()).toHaveTextContent("Claude Opus 5.5, comment: one");

    settle(3_000);
    expect(announcements()).toHaveTextContent(
      "4 new lines. Latest, Claude Opus 5.5, comment: line 6",
    );
  });

  it("says nothing once the guest turned announcements off, though the lines are listed", () => {
    const { serve, feel } = renderRoom(matchAgainst(CLAUDE));
    act(() => {
      feel.preferences.setAnnounceCommentary(false);
    });

    serve(commentedEvent(2, wireLine(2, { text: "Hitting loose." })));
    settle(10_000);

    expect(announcements()).toBeEmptyDOMElement();
    expect(screen.getByText("Hitting loose.")).toBeVisible();
  });

  it("does not read out what was said while it was off when it is turned on again", () => {
    const { serve, feel } = renderRoom(matchAgainst(CLAUDE));
    act(() => {
      feel.preferences.setAnnounceCommentary(false);
    });
    serve(commentedEvent(2, wireLine(2, { text: "while off" })));
    settle();

    act(() => {
      feel.preferences.setAnnounceCommentary(true);
    });
    settle(10_000);

    expect(announcements()).toBeEmptyDOMElement();
  });

  it("announces on the Moves tab too", async () => {
    vi.useRealTimers();
    const { serve } = renderRoom(matchAgainst(CLAUDE));
    await userEvent.click(tab("Moves"));
    vi.useFakeTimers();

    serve(commentedEvent(2, wireLine(2, { text: "Heard from Moves." })));
    settle();

    expect(announcements()).toHaveTextContent("Heard from Moves.");
  });
});
