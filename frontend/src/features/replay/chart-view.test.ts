import { describe, expect, it } from "vitest";

import { type ChartFacts, chartFacts, winSeries, xOfIndex } from "../../domain/replay";
import {
  type MatchEvent,
  type ReplayFrame,
  type Seats,
  toReplayFrame,
} from "../../shared/match";
import { FINISHED_REPLAY, withAnalysis } from "../../test/replay-fixtures";
import {
  CHART_NOTE,
  CHART_PLOT,
  CHART_VIEW,
  chanceNow,
  chartFramesOf,
  chartOwner,
  chartSummary,
  indexOfPointer,
  markerOf,
  NO_CHART_TEXT,
  percent,
} from "./chart-view";

const FRAMES: readonly ReplayFrame[] =
  withAnalysis(FINISHED_REPLAY).frames.map(toReplayFrame);

const [FRAME] = FRAMES;
const USER = { id: "u1", displayName: "Alice", kind: "guest" } as const;
const BOT = { id: "u2", displayName: "Random", kind: "bot" } as const;
const SEATS = { white: USER, black: BOT } as unknown as Seats;
const HOT_SEAT = { white: USER, black: USER } as unknown as Seats;

describe("markerOf", () => {
  it.each<[MatchEvent["type"], ReturnType<typeof markerOf>]>([
    ["game_started", "game-start"],
    ["cube_offered", "double"],
    ["cube_taken", null],
    ["cube_dropped", null],
    ["play_made", null],
    ["match_created", null],
  ])("reads %s as %s", (type, marker) => {
    const event = { type } as unknown as MatchEvent;
    expect(markerOf(event)).toBe(marker);
  });
});

describe("chartFramesOf", () => {
  it("takes the chances of the viewer's side, one entry per frame", () => {
    const white = chartFramesOf(FRAMES, "white");
    const black = chartFramesOf(FRAMES, "black");
    expect(white).toHaveLength(FRAMES.length);
    expect(white[3]?.chances).toEqual({ win: 0.52, gammon: 0.13 });
    expect(black[3]?.chances).toEqual({ win: 0.48, gammon: 0.12 });
  });

  it("has no chances where the frame has no analysis, and marks games and doubles", () => {
    const white = chartFramesOf(FRAMES, "white");
    expect(white.map((entry) => entry.chances === null)).toEqual(
      FRAMES.map((frame) => frame.analysis === null),
    );
    expect(
      white.flatMap((entry, index) => (entry.marker === null ? [] : [index])),
    ).toEqual([2, 5, 14]);
    expect(white[2]?.marker).toBe("game-start");
    expect(white[5]?.marker).toBe("double");
  });
});

describe("chartOwner", () => {
  it("says Your for a guest's own seat, and the side's name in hot-seat", () => {
    expect(chartOwner(SEATS, "white")).toBe("Your");
    expect(chartOwner(HOT_SEAT, "white")).toBe("White's");
    expect(chartOwner(HOT_SEAT, "black")).toBe("Black's");
  });
});

describe("percent", () => {
  it("rounds a chance to a whole percent", () => {
    expect(percent(0.524)).toBe("52%");
    expect(percent(0.5)).toBe("50%");
    expect(percent(1)).toBe("100%");
    expect(percent(0)).toBe("0%");
  });
});

function factsOf(frames: readonly ReplayFrame[]): ChartFacts {
  const facts = chartFacts(winSeries(chartFramesOf(frames, "white")));
  if (facts === null) {
    throw new Error("the frames have no analysis");
  }
  return facts;
}

describe("chartSummary", () => {
  it("states the start, the biggest swing and the end", () => {
    expect(chartSummary(factsOf(FRAMES), "Your")).toBe(
      "Over 2 games, your chance to win starts at 52% (event 4), the biggest swing is from 60% to 35% (events 10 to 11), and it ends at 0% (event 23).",
    );
  });

  it("speaks of one game without counting it", () => {
    expect(chartSummary(factsOf(FRAMES.slice(0, 12)), "White's")).toBe(
      "White's chance to win starts at 52% (event 4), the biggest swing is from 60% to 35% (events 10 to 11), and it ends at 35% (event 12).",
    );
  });

  it("leaves the swing out when the chance never changes", () => {
    expect(chartSummary(factsOf(FRAMES.slice(4, 6)), "Your")).toBe(
      "Your chance to win starts at 60% (event 1) and ends at 60% (event 2), with no swing.",
    );
  });

  it("says so when the network valued a single position", () => {
    expect(chartSummary(factsOf(FRAMES.slice(3, 4)), "Your")).toBe(
      "Your chance to win is 52% at event 1, the only position the network valued.",
    );
  });
});

describe("chanceNow", () => {
  const series = winSeries(chartFramesOf(FRAMES, "white"));

  it("gives the chance to win and the chance of a gammon or better", () => {
    expect(chanceNow(series.runs[0]?.[0] ?? null, "Your")).toBe(
      "Your chance to win: 52%, gammon or better: 13%.",
    );
  });

  it("says the network gave none for a frame without a point", () => {
    expect(chanceNow(null, "Your")).toBe(
      "The network gives no estimate for this event.",
    );
  });
});

describe("the chart's words", () => {
  it("say what the numbers are, and why there may be no chart", () => {
    expect(CHART_NOTE).toBe(
      "The TD network's estimate for a single game, without the cube: not a solved position, and not the match equity.",
    );
    expect(NO_CHART_TEXT).toContain("no analysis");
    expect(FRAME?.analysis).toBeNull();
  });
});

describe("indexOfPointer", () => {
  it("reads a click in the SVG's own units, whatever size it is drawn at", () => {
    const x = xOfIndex(10, 23, CHART_PLOT);
    expect(indexOfPointer(x, 0, CHART_VIEW.width, 23)).toBe(10);
    expect(indexOfPointer(100 + x / 2, 100, CHART_VIEW.width / 2, 23)).toBe(10);
  });

  it("finds the ends from outside the plot", () => {
    expect(indexOfPointer(-50, 0, 400, 23)).toBe(0);
    expect(indexOfPointer(900, 0, 400, 23)).toBe(22);
  });

  it("finds nothing in an element with no width", () => {
    expect(indexOfPointer(10, 0, 0, 23)).toBeNull();
  });
});
