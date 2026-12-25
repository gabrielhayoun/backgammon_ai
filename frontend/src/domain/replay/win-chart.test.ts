import { describe, expect, it } from "vitest";

import {
  bandPath,
  type ChartFrame,
  type ChartMarker,
  type ChartPlot,
  chartFacts,
  indexOfX,
  linePath,
  MAX_CHART_POINTS,
  pointAt,
  reduceSeries,
  winSeries,
  xOfIndex,
  yOfChance,
} from "./win-chart";

const PLOT: ChartPlot = { left: 40, top: 10, width: 200, height: 100 };

function frame(win: number | null, marker: ChartMarker | null = null): ChartFrame {
  return {
    chances: win === null ? null : { win, gammon: win / 4 },
    marker,
  };
}

/** Two games: created, start, three points, a double, the end; then start and two more. */
const TWO_GAMES: readonly ChartFrame[] = [
  frame(null),
  frame(null, "game-start"),
  frame(0.5),
  frame(0.6),
  frame(0.6, "double"),
  frame(1),
  frame(null, "game-start"),
  frame(0.5),
  frame(0.3),
];

describe("winSeries", () => {
  it("makes a point of each frame that has chances, and none of the others", () => {
    const series = winSeries(TWO_GAMES);
    expect(series.count).toBe(9);
    expect(series.runs.flat().map((point) => point.index)).toEqual([2, 3, 4, 5, 7, 8]);
  });

  it("carries the win and the gammon chances of the frame", () => {
    const [first] = winSeries([frame(0.8)]).runs.flat();
    expect(first).toEqual({ index: 0, win: 0.8, gammon: 0.2, game: 1 });
  });

  it("splits the points into one run per game, and numbers the games", () => {
    const { runs } = winSeries(TWO_GAMES);
    expect(runs.map((run) => run.map((point) => point.game))).toEqual([
      [1, 1, 1, 1],
      [2, 2],
    ]);
  });

  it("lists the indexes of the game starts and of the doubles", () => {
    const series = winSeries(TWO_GAMES);
    expect(series.starts).toEqual([1, 6]);
    expect(series.doubles).toEqual([4]);
  });

  it("has no run for a game without a point", () => {
    const series = winSeries([frame(null, "game-start"), frame(null)]);
    expect(series.runs).toEqual([]);
    expect(series.starts).toEqual([0]);
  });

  it("counts points before any game start as the first game", () => {
    const { runs } = winSeries([frame(0.4), frame(0.5)]);
    expect(runs).toHaveLength(1);
    expect(runs[0]?.map((point) => point.game)).toEqual([1, 1]);
  });

  it("is empty for no frames", () => {
    expect(winSeries([])).toEqual({ count: 0, runs: [], starts: [], doubles: [] });
  });
});

describe("reduceSeries", () => {
  function long(length: number, win: (index: number) => number): readonly ChartFrame[] {
    return Array.from({ length }, (_, index) => frame(win(index)));
  }

  it("keeps a series that fits the budget as it is", () => {
    const series = winSeries(TWO_GAMES);
    expect(reduceSeries(series, 6)).toBe(series);
  });

  it("bounds the points of a long run, keeping its first, last and extremes", () => {
    const series = winSeries(long(1000, (index) => 0.5 + 0.4 * Math.sin(index / 7)));
    const reduced = reduceSeries(series, 100);
    const kept = reduced.runs.flat();
    expect(kept.length).toBeLessThanOrEqual(100);
    expect(kept.length).toBeGreaterThan(20);
    const all = series.runs.flat();
    expect(kept[0]).toEqual(all[0]);
    expect(kept.at(-1)).toEqual(all.at(-1));
    expect(Math.max(...kept.map((point) => point.win))).toBe(
      Math.max(...all.map((point) => point.win)),
    );
    expect(Math.min(...kept.map((point) => point.win))).toBe(
      Math.min(...all.map((point) => point.win)),
    );
  });

  it("keeps the markers and the frame count", () => {
    const series = winSeries([...TWO_GAMES, ...TWO_GAMES, ...TWO_GAMES]);
    const reduced = reduceSeries(series, 8);
    expect(reduced.count).toBe(series.count);
    expect(reduced.starts).toEqual(series.starts);
    expect(reduced.doubles).toEqual(series.doubles);
  });

  it("shares the budget among the games in proportion to their length", () => {
    const frames = [
      frame(null, "game-start"),
      ...long(900, (index) => (index % 2) / 2 + 0.25),
      frame(null, "game-start"),
      ...long(100, (index) => (index % 2) / 2 + 0.25),
    ];
    const [big, small] = reduceSeries(winSeries(frames), 100).runs;
    expect(big?.length).toBeLessThanOrEqual(90);
    expect(small?.length).toBeLessThanOrEqual(10);
    expect(small?.length).toBeGreaterThanOrEqual(4);
  });

  it("gives every game room for its first and last points and its extremes", () => {
    const frames = Array.from({ length: 30 }, (_, game) => [
      frame(null, "game-start"),
      ...long(20, (index) => (index === 10 ? 0.9 : 0.5)),
      frame(game % 2),
    ]).flat();
    const reduced = reduceSeries(winSeries(frames), 40);
    expect(reduced.runs).toHaveLength(30);
    for (const run of reduced.runs) {
      expect(run.length).toBeGreaterThanOrEqual(2);
    }
  });

  it("budgets MAX_CHART_POINTS by default", () => {
    expect(MAX_CHART_POINTS).toBe(400);
    const series = winSeries(long(2000, (index) => (index % 5) / 5));
    expect(reduceSeries(series).runs.flat().length).toBeLessThanOrEqual(400);
  });
});

describe("scales", () => {
  it("puts the first frame at the left and the last at the right", () => {
    expect(xOfIndex(0, 11, PLOT)).toBe(40);
    expect(xOfIndex(10, 11, PLOT)).toBe(240);
    expect(xOfIndex(5, 11, PLOT)).toBe(140);
  });

  it("puts a lone frame in the middle", () => {
    expect(xOfIndex(0, 1, PLOT)).toBe(140);
    expect(xOfIndex(0, 0, PLOT)).toBe(140);
  });

  it("puts 100% at the top and 0% at the bottom, and clamps what is outside", () => {
    expect(yOfChance(1, PLOT)).toBe(10);
    expect(yOfChance(0, PLOT)).toBe(110);
    expect(yOfChance(0.5, PLOT)).toBe(60);
    expect(yOfChance(1.5, PLOT)).toBe(10);
    expect(yOfChance(-0.5, PLOT)).toBe(110);
  });

  it("finds the nearest frame of an x, within the replay", () => {
    expect(indexOfX(40, 11, PLOT)).toBe(0);
    expect(indexOfX(240, 11, PLOT)).toBe(10);
    expect(indexOfX(146, 11, PLOT)).toBe(5);
    expect(indexOfX(155, 11, PLOT)).toBe(6);
    expect(indexOfX(-100, 11, PLOT)).toBe(0);
    expect(indexOfX(900, 11, PLOT)).toBe(10);
  });

  it("finds frame 0 when there is one frame or none", () => {
    expect(indexOfX(100, 1, PLOT)).toBe(0);
    expect(indexOfX(100, 0, PLOT)).toBe(0);
  });

  it("round-trips every frame", () => {
    for (let index = 0; index < 23; index += 1) {
      expect(indexOfX(xOfIndex(index, 23, PLOT), 23, PLOT)).toBe(index);
    }
  });
});

describe("paths", () => {
  const [run] = winSeries([frame(null), frame(0.5), frame(1), frame(0)]).runs;

  it("draws a run's win as a line through its points", () => {
    expect(linePath(run ?? [], 4, PLOT, "win")).toBe("M106.7 60L173.3 10L240 110");
  });

  it("draws a run's gammon chance as a line of its own", () => {
    expect(linePath(run ?? [], 4, PLOT, "gammon")).toBe("M106.7 97.5L173.3 85L240 110");
  });

  it("closes the band under the gammon line down to 0%", () => {
    expect(bandPath(run ?? [], 4, PLOT)).toBe(
      "M106.7 110L106.7 97.5L173.3 85L240 110L240 110Z",
    );
  });

  it("draws a single point as a dot, and gives it no band", () => {
    const [lone] = winSeries([frame(0.5)]).runs;
    expect(linePath(lone ?? [], 1, PLOT, "win")).toBe("M140 60l0 0");
    expect(bandPath(lone ?? [], 1, PLOT)).toBe("");
  });

  it("draws nothing for a run with no point", () => {
    expect(linePath([], 4, PLOT, "win")).toBe("");
    expect(bandPath([], 4, PLOT)).toBe("");
  });
});

describe("chartFacts and pointAt", () => {
  it("has none for a series without points", () => {
    expect(chartFacts(winSeries([frame(null)]))).toBeNull();
  });

  it("gives the first point, the last, the games and the biggest swing", () => {
    const facts = chartFacts(winSeries(TWO_GAMES));
    expect(facts?.games).toBe(2);
    expect(facts?.first.index).toBe(2);
    expect(facts?.last.index).toBe(8);
    expect(facts?.swing?.from.index).toBe(7);
    expect(facts?.swing?.to.index).toBe(8);
  });

  it("measures a swing between two consecutive points of one game", () => {
    const facts = chartFacts(
      winSeries([frame(0.5), frame(0.6), frame(0.2), frame(0.25)]),
    );
    expect(facts?.swing?.from).toMatchObject({ index: 1, win: 0.6 });
    expect(facts?.swing?.to).toMatchObject({ index: 2, win: 0.2 });
  });

  it("never reads the end of a game, which is its result, as a swing", () => {
    const facts = chartFacts(
      winSeries([
        frame(null, "game-start"),
        frame(0.5),
        frame(0.6),
        frame(1),
        frame(null, "game-start"),
        frame(0.5),
        frame(0.45),
        frame(0),
      ]),
    );
    expect(facts?.swing?.from).toMatchObject({ index: 1, win: 0.5 });
    expect(facts?.swing?.to).toMatchObject({ index: 2, win: 0.6 });
  });

  it("never reads the reset between games as a swing", () => {
    const facts = chartFacts(
      winSeries([
        frame(null, "game-start"),
        frame(0.5),
        frame(0.52),
        frame(1),
        frame(null, "game-start"),
        frame(0.5),
        frame(0.51),
      ]),
    );
    expect(facts?.swing?.from).toMatchObject({ index: 1 });
    expect(facts?.swing?.to).toMatchObject({ index: 2 });
  });

  it("has no swing when nothing changes or there is a single point", () => {
    expect(chartFacts(winSeries([frame(0.5), frame(0.5)]))?.swing).toBeNull();
    expect(chartFacts(winSeries([frame(0.5)]))?.swing).toBeNull();
  });

  it("finds the point at an index, or none", () => {
    const series = winSeries(TWO_GAMES);
    expect(pointAt(series, 3)?.win).toBe(0.6);
    expect(pointAt(series, 1)).toBeNull();
    expect(pointAt(series, 99)).toBeNull();
  });
});
