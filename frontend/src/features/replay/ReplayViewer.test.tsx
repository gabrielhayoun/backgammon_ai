import { fireEvent, screen } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { toReplayPage } from "../../shared/match";
import { axeViolations } from "../../test/axe";
import { renderWithProviders } from "../../test/render-app";
import { FINISHED_REPLAY, withAnalysis } from "../../test/replay-fixtures";
import { ReplayViewer } from "./ReplayViewer";

const REPLAY = toReplayPage(FINISHED_REPLAY, 0);
const ANALYSED = toReplayPage(withAnalysis(FINISHED_REPLAY), 0);
const ALICE = REPLAY.seats.white;
const LINKS = { history: () => null, room: () => null };

afterEach(() => {
  vi.restoreAllMocks();
});

describe("ReplayViewer", () => {
  it("says so when a match has no events to replay", () => {
    renderWithProviders(
      <ReplayViewer
        bots={null}
        replay={{ ...REPLAY, frames: [] }}
        me={ALICE}
        frame={null}
        onFrameChange={vi.fn()}
        links={{ history: () => null, room: () => null }}
      />,
    );

    expect(screen.getByText("This match has no events to replay.")).toBeVisible();
    expect(screen.queryByRole("slider")).toBeNull();
  });

  it("turns the board to the guest's seat: Black at the bottom for Black's guest", () => {
    renderWithProviders(
      <ReplayViewer
        bots={null}
        replay={REPLAY}
        me={REPLAY.seats.black}
        frame={5}
        onFrameChange={vi.fn()}
        links={{ history: () => null, room: () => null }}
      />,
    );

    // Points are numbered from the viewer's side, so Black reads its own home board.
    expect(screen.getByRole("listitem", { name: "Black: Random" })).toHaveTextContent(
      "(you)",
    );
    expect(
      screen.getByRole("button", { name: "Point 6: 5 Black checkers" }),
    ).toBeVisible();
  });

  describe("with the network's analysis", () => {
    function renderAnalysed(frame: number | null, onFrameChange = vi.fn()) {
      renderWithProviders(
        <main>
          <ReplayViewer
            bots={null}
            replay={ANALYSED}
            me={ALICE}
            frame={frame}
            onFrameChange={onFrameChange}
            links={LINKS}
          />
        </main>,
      );
      return onFrameChange;
    }

    it("shows the win-probability chart under the controls", () => {
      renderAnalysed(null);

      expect(screen.getByRole("heading", { name: "Win probability" })).toBeVisible();
      expect(
        screen.getByRole("img", {
          name: /^Over 2 games, your chance to win starts at 52%/,
        }),
      ).toBeVisible();
    });

    it("draws the chart for the guest's side: Black's guest sees Black's chance", () => {
      renderWithProviders(
        <ReplayViewer
          bots={null}
          replay={ANALYSED}
          me={ANALYSED.seats.black}
          frame={null}
          onFrameChange={vi.fn()}
          links={LINKS}
        />,
      );

      expect(
        screen.getByRole("img", { name: /your chance to win starts at 48%/ }),
      ).toBeVisible();
    });

    it("names the side in hot-seat, where one guest holds both and White is shown", () => {
      renderWithProviders(
        <ReplayViewer
          bots={null}
          replay={{ ...ANALYSED, seats: { white: ALICE, black: ALICE } }}
          me={ALICE}
          frame={null}
          onFrameChange={vi.fn()}
          links={LINKS}
        />,
      );

      expect(
        screen.getByRole("img", {
          name: /^Over 2 games, White's chance to win starts at 52%/,
        }),
      ).toBeVisible();
    });

    it("says the chance at the event shown in the live region, after the event", () => {
      renderAnalysed(11);

      expect(screen.getByRole("status", { name: "Current event" })).toHaveTextContent(
        /^Event 11 of 23: .* Your chance to win: 35%, gammon or better: 9%\.$/,
      );
    });

    it("adds nothing to the live region at an event the network did not value", () => {
      renderAnalysed(1);

      const status = screen.getByRole("status", { name: "Current event" });
      expect(status).toHaveTextContent(/^Event 1 of 23: /);
      expect(status).not.toHaveTextContent("chance to win");
    });

    it("moves the viewer where the chart is clicked, as the scrubber does", () => {
      vi.spyOn(Element.prototype, "getBoundingClientRect").mockReturnValue(
        new DOMRect(0, 0, 400, 180),
      );
      const onFrameChange = renderAnalysed(null);
      const chart = screen.getByRole("img", { name: /your chance to win/ });

      // The last frame's x is the plot's right edge: 40 + 352.
      fireEvent.click(chart, { clientX: 392 });

      expect(onFrameChange).toHaveBeenCalledExactlyOnceWith(23);
    });

    it("keeps the viewer's keys working from the chart's table toggle", async () => {
      const onFrameChange = renderAnalysed(5);

      screen.getByRole("button", { name: "Show data table" }).focus();
      await userEvent.keyboard("{ArrowRight}");

      expect(onFrameChange).toHaveBeenCalledExactlyOnceWith(6);
    });

    it("has no accessibility violation, with the table open too", async () => {
      renderAnalysed(11);
      await userEvent.click(screen.getByRole("button", { name: "Show data table" }));

      expect(await axeViolations(document.body)).toEqual([]);
    });
  });

  describe("without analysis", () => {
    it("shows no chart, says why, and leaves the live region as it was", () => {
      renderWithProviders(
        <ReplayViewer
          bots={null}
          replay={REPLAY}
          me={ALICE}
          frame={11}
          onFrameChange={vi.fn()}
          links={LINKS}
        />,
      );

      expect(screen.getByRole("heading", { name: "Win probability" })).toBeVisible();
      expect(screen.getByText(/There is no win-probability chart/)).toBeVisible();
      expect(screen.queryByRole("img", { name: /chance to win/ })).toBeNull();
      expect(
        screen.getByRole("status", { name: "Current event" }),
      ).not.toHaveTextContent("chance to win");
      expect(screen.getByRole("slider", { name: "Event" })).toBeVisible();
    });
  });
});
