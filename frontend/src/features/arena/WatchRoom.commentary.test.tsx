import { act, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { botMatchSnapshot, welcomeFrame } from "../../test/arena-fixtures";
import { axeViolations } from "../../test/axe";
import { claudeCatalogue } from "../../test/bot-catalogue";
import { commentedEvent, noticeLine, wireLine } from "../../test/commentary";
import { createTestFeel } from "../../test/game-feel";
import { setPrefersReducedMotion } from "../../test/match-media";
import { renderWithProviders } from "../../test/render-app";
import { createTestWatch } from "../../test/watch-sessions";
import { toBotCatalogue } from "../../shared/match";
import { WatchRoom, type WatchLinks } from "./WatchRoom";

const LINKS: WatchLinks = {
  arena: (content) => <a href="/arena">{content}</a>,
  replay: (matchId, content) => <a href={`/matches/${matchId}/replay`}>{content}</a>,
};

function renderWatch() {
  setPrefersReducedMotion(true);
  const test = createTestWatch(botMatchSnapshot(1));
  const feel = createTestFeel(test.session, test.scheduler, null);
  const view = renderWithProviders(
    <WatchRoom
      session={test.session}
      feel={feel}
      bots={toBotCatalogue(claudeCatalogue())}
      onReload={vi.fn<() => void>()}
      links={LINKS}
    />,
  );
  act(() => {
    test.server.accept();
    test.server.last.deliver(welcomeFrame());
  });
  const serve = (...frames: unknown[]) => {
    act(() => {
      for (const frame of frames) {
        test.server.last.deliver(frame);
      }
    });
  };
  return { ...test, ...view, serve };
}

describe("WatchRoom's commentary (Claude against the network, BG-69)", () => {
  it("lists what both bots say, each named by its bot and its colour, in event order", () => {
    const { serve } = renderWatch();

    serve(
      commentedEvent(
        2,
        wireLine(2, {
          side: "white",
          text: "I will make my five-point.",
        }),
      ),
      commentedEvent(
        3,
        wireLine(3, {
          author: "bot-td-1ply",
          side: "black",
          kind: "analysis",
          text: "TD 1-ply: wins 44%, gammon 12%",
        }),
      ),
    );

    expect(screen.getByRole("tab", { name: "Commentary" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    const lines = within(screen.getByRole("list", { name: "Commentary" })).getAllByRole(
      "listitem",
    );
    expect(lines.map((line) => line.textContent)).toEqual([
      "Claude Opus 5.5 (White)CommentI will make my five-point.",
      "TD 1-ply (Black)AnalysisTD 1-ply: wins 44%, gammon 12%",
    ]);
  });

  it("says in words which seat fell back, beside the connection's status", () => {
    const { serve } = renderWatch();

    serve(commentedEvent(2, { ...noticeLine(2), side: "white" }));

    const notices = screen.getByRole("list", { name: "Bot notices" });
    expect(notices).toHaveTextContent(/^White: Claude Opus 5\.5 is resting/);
    expect(screen.getByRole("status", { name: "Connection" })).toBeVisible();
  });

  it("has no control to speak for a bot: only the tabs and the settings act", () => {
    const { serve } = renderWatch();
    serve(commentedEvent(2, wireLine(2)));

    expect(screen.queryByRole("textbox")).toBeNull();
    expect(
      screen.queryByRole("button", { name: /roll|play|double|resign/i }),
    ).toBeNull();
  });

  it("is axe clean with lines of every kind", async () => {
    const { serve, container } = renderWatch();
    serve(
      commentedEvent(2, wireLine(2)),
      commentedEvent(3, { ...noticeLine(3), side: "white" }),
    );

    expect(await axeViolations(container)).toEqual([]);
  });
});
