import { fireEvent, render, screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  type ChartFrame,
  type ReplayCommand,
  frameOfIndex,
  winSeries,
  xOfIndex,
} from "../../domain/replay";
import { toReplayFrame } from "../../shared/match";
import { axeViolations } from "../../test/axe";
import { FINISHED_REPLAY, withAnalysis } from "../../test/replay-fixtures";
import { CHART_PLOT } from "./chart-view";
import { chartFramesOf } from "./chart-view";
import { WinChart } from "./WinChart";

const ANALYSED = chartFramesOf(
  withAnalysis(FINISHED_REPLAY).frames.map(toReplayFrame),
  "white",
);
const UNANALYSED = chartFramesOf(FINISHED_REPLAY.frames.map(toReplayFrame), "white");

interface HarnessProps {
  readonly frames: readonly ChartFrame[];
  readonly initial?: number;
  readonly owner?: string;
  readonly onSeek?: (frame: number) => void;
  readonly onCommand?: (command: ReplayCommand) => void;
}

// The viewer owns the index; the harness plays its part.
function Harness({
  frames,
  initial = 0,
  owner = "Your",
  onSeek = () => undefined,
  onCommand = () => undefined,
}: HarnessProps) {
  const [index, setIndex] = useState(initial);
  return (
    <WinChart
      series={winSeries(frames)}
      index={index}
      owner={owner}
      onSeek={(frame) => {
        onSeek(frame);
        setIndex(frame - 1);
      }}
      onCommand={onCommand}
    />
  );
}

function plot(container: HTMLElement): SVGSVGElement {
  const svg = container.querySelector("svg[role='img']");
  if (!(svg instanceof SVGSVGElement)) {
    throw new Error("no chart");
  }
  return svg;
}

/** jsdom has no layout: the chart is drawn at its view box's own size. */
function drawnAt(width: number): void {
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockReturnValue(
    new DOMRect(0, 0, width, (width * 180) / 400),
  );
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("WinChart", () => {
  it("draws the chance to win, with its summary as the text alternative", () => {
    const { container } = render(<Harness frames={ANALYSED} />);

    expect(
      screen.getByRole("heading", { name: "Win probability", level: 2 }),
    ).toBeVisible();
    const summary =
      "Over 2 games, your chance to win starts at 52% (event 4), the biggest swing is from 60% to 35% (events 10 to 11), and it ends at 0% (event 23).";
    expect(screen.getByText(summary)).toBeVisible();
    expect(screen.getByRole("img", { name: summary })).toBe(plot(container));
  });

  it("says what the numbers are", () => {
    render(<Harness frames={ANALYSED} />);

    expect(
      screen.getByText(/estimate for a single game, without the cube/),
    ).toBeVisible();
    expect(
      screen.getByText(/not a solved position, and not the match equity/),
    ).toBeVisible();
  });

  it("explains the lines and marks in words, so that colour is not all there is", () => {
    render(<Harness frames={ANALYSED} />);

    const legend = screen.getByRole("list", { name: "Legend" });
    const items = within(legend)
      .getAllByRole("listitem")
      .map((item) => item.textContent);
    expect(items).toEqual([
      "Chance to win (solid line)",
      "Chance of a gammon or better (dashed line, shaded)",
      "Start of a game (dotted line)",
      "Double offered (diamond)",
      "Event shown (vertical line)",
    ]);
  });

  it("draws a line and a band for each game, a mark for each start and each double", () => {
    const { container } = render(<Harness frames={ANALYSED} />);

    expect(container.querySelectorAll("[data-part='win-line']")).toHaveLength(2);
    expect(container.querySelectorAll("[data-part='gammon-band']")).toHaveLength(2);
    expect(container.querySelectorAll("[data-part='gammon-line']")).toHaveLength(2);
    expect(container.querySelectorAll("[data-part='game-start']")).toHaveLength(2);
    expect(screen.getByText("G1")).toBeInTheDocument();
    expect(screen.getByText("G2")).toBeInTheDocument();
    expect(container.querySelectorAll("[data-part='double']")).toHaveLength(1);
  });

  it("marks the frame shown with a cursor that moves with the index", () => {
    const { container } = render(<Harness frames={ANALYSED} initial={9} />);
    const cursor = () => container.querySelector("[data-part='cursor']");

    expect(Number(cursor()?.getAttribute("x1"))).toBeCloseTo(
      xOfIndex(9, ANALYSED.length, CHART_PLOT),
      0,
    );
    expect(container.querySelector("[data-part='cursor-dot']")).not.toBeNull();
  });

  it("has a cursor but no dot where the frame has no chances", () => {
    const { container } = render(<Harness frames={ANALYSED} initial={0} />);

    expect(container.querySelector("[data-part='cursor']")).not.toBeNull();
    expect(container.querySelector("[data-part='cursor-dot']")).toBeNull();
  });

  it("says the chance at the frame shown, and that there is none where it has none", () => {
    const { unmount } = render(<Harness frames={ANALYSED} initial={9} />);
    expect(
      screen.getByText("Event 10: Your chance to win: 60%, gammon or better: 15%."),
    ).toBeVisible();
    unmount();

    render(<Harness frames={ANALYSED} initial={0} />);
    expect(
      screen.getByText("Event 1: The network gives no estimate for this event."),
    ).toBeVisible();
  });

  it("moves the viewer to the frame that a click on the chart means", () => {
    drawnAt(400);
    const onSeek = vi.fn<(frame: number) => void>();
    const { container } = render(<Harness frames={ANALYSED} onSeek={onSeek} />);

    fireEvent.click(plot(container), {
      clientX: xOfIndex(10, ANALYSED.length, CHART_PLOT),
    });

    expect(onSeek).toHaveBeenCalledExactlyOnceWith(frameOfIndex(10));
    expect(
      screen.getByText("Event 11: Your chance to win: 35%, gammon or better: 9%."),
    ).toBeVisible();
  });

  it("reads a click at the size the chart is drawn at", () => {
    drawnAt(200);
    const onSeek = vi.fn<(frame: number) => void>();
    const { container } = render(<Harness frames={ANALYSED} onSeek={onSeek} />);

    fireEvent.click(plot(container), {
      clientX: xOfIndex(20, ANALYSED.length, CHART_PLOT) / 2,
    });

    expect(onSeek).toHaveBeenCalledExactlyOnceWith(frameOfIndex(20));
  });

  it("does not move the viewer when it has no size to read a click from", () => {
    const onSeek = vi.fn<(frame: number) => void>();
    const { container } = render(<Harness frames={ANALYSED} onSeek={onSeek} />);

    fireEvent.click(plot(container), { clientX: 100 });

    expect(onSeek).not.toHaveBeenCalled();
  });

  it("takes no tab stop but its table toggle", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <>
        <button type="button">Before</button>
        <Harness frames={ANALYSED} />
      </>,
    );

    await user.tab();
    await user.tab();

    expect(screen.getByRole("button", { name: "Show data table" })).toHaveFocus();
    expect(
      container.querySelectorAll("button, a, input, select, textarea, [tabindex]"),
    ).toHaveLength(2);
  });

  it("passes the viewer's keys on from its table toggle", async () => {
    const user = userEvent.setup();
    const onCommand = vi.fn<(command: ReplayCommand) => void>();
    render(<Harness frames={ANALYSED} onCommand={onCommand} />);

    screen.getByRole("button", { name: "Show data table" }).focus();
    await user.keyboard("{ArrowRight}");
    await user.keyboard("{Shift>}{ArrowLeft}{/Shift}");

    expect(onCommand).toHaveBeenNthCalledWith(1, {
      kind: "step",
      unit: "event",
      direction: "forward",
    });
    expect(onCommand).toHaveBeenNthCalledWith(2, {
      kind: "step",
      unit: "turn",
      direction: "back",
    });
  });

  it("opens a table of the points behind the chart, and marks the frame shown", async () => {
    const user = userEvent.setup();
    render(<Harness frames={ANALYSED} initial={10} />);
    const toggle = screen.getByRole("button", { name: "Show data table" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();

    await user.click(toggle);

    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(toggle).toHaveAccessibleName("Hide data table");
    const table = screen.getByRole("table", { name: /Your chance to win by event/ });
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((header) => header.textContent),
    ).toEqual(["Event", "Game", "Chance to win", "Gammon or better", "Note"]);
    expect(within(table).getAllByRole("row")).toHaveLength(1 + 19);
    expect(
      within(table).getByRole("row", { name: "11 1 35% 9% Shown now" }),
    ).toBeVisible();
    expect(
      within(table).getByRole("row", { name: "6 1 60% 15% Double offered" }),
    ).toBeVisible();
    expect(within(table).getByRole("row", { name: "23 2 0% 0%" })).toBeVisible();

    await user.click(toggle);

    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("reduces a long replay, and says so in its table", async () => {
    const user = userEvent.setup();
    const long: ChartFrame[] = [
      { chances: null, marker: "game-start" },
      ...Array.from({ length: 2000 }, (_, index) => ({
        chances: { win: 0.5 + 0.4 * Math.sin(index / 9), gammon: 0.1 },
        marker: null,
      })),
    ];
    const { container } = render(<Harness frames={long} />);

    await user.click(screen.getByRole("button", { name: "Show data table" }));

    const rows = within(screen.getByRole("table")).getAllByRole("row").length - 1;
    expect(rows).toBeLessThanOrEqual(400);
    expect(rows).toBeGreaterThan(100);
    expect(
      screen.getByRole("table", {
        name: new RegExp(
          `Reduced to ${String(rows)} of 2,000 points, keeping the highs and lows`,
        ),
      }),
    ).toBeVisible();
    const drawn = container.querySelector("[data-part='win-line']")?.getAttribute("d");
    expect(drawn?.split("L").length).toBeLessThanOrEqual(400);
  });

  it("says for a match played by one guest on both sides whose chance it is", () => {
    render(<Harness frames={ANALYSED} owner="White's" />);

    expect(
      screen.getByText(/^Over 2 games, White's chance to win starts at/),
    ).toBeVisible();
  });

  it("shows no chart, and why, when no frame has an analysis", () => {
    const { container } = render(<Harness frames={UNANALYSED} />);

    expect(screen.getByRole("heading", { name: "Win probability" })).toBeVisible();
    expect(
      screen.getByText(/There is no win-probability chart for this replay/),
    ).toBeVisible();
    expect(container.querySelector("svg")).toBeNull();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});

describe("WinChart accessibility", () => {
  it.each([
    ["with its chart", ANALYSED],
    ["without analysis", UNANALYSED],
  ])("has no axe violations %s", async (_name, frames) => {
    const { container } = render(
      <main>
        <Harness frames={frames} initial={9} />
      </main>,
    );
    expect(await axeViolations(container)).toEqual([]);
  });

  it("has no axe violations with its table open", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <main>
        <Harness frames={ANALYSED} />
      </main>,
    );
    await user.click(screen.getByRole("button", { name: "Show data table" }));
    expect(await axeViolations(container)).toEqual([]);
  });
});
