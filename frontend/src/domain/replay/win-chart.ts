/**
 * The win-probability chart of the replay (BG-70), as pure functions: the points of the
 * chart from one entry per frame, their reduction to a bounded number, the scales that put
 * them in a plot, and the facts a text alternative states. It plots numbers the server
 * sent and computes no probability and no position (ADR-003); it knows no wire type, so
 * the feature builds a {@link ChartFrame} per frame (spec Q002). The way `BoardGeometry`
 * serves the board (ADR-007), the component only draws what these functions place.
 *
 * @packageDocumentation
 */

/** What a frame is on the chart besides a point: a game starts, or a double is offered. */
export type ChartMarker = "game-start" | "double";

/** The chances of the viewer's side in the position of a frame, each from 0 to 1. */
export interface ChartChances {
  /** The chance of a win. */
  readonly win: number;
  /** The chance of a gammon or better, which is within the chance of a win. */
  readonly gammon: number;
}

/** What the chart reads of a frame of the replay. */
export interface ChartFrame {
  /** The viewer's chances, or `null` when the frame has no analysis. */
  readonly chances: ChartChances | null;
  readonly marker: ChartMarker | null;
}

/** One point of the chart: a frame that has chances. */
export interface ChartPoint extends ChartChances {
  /** The index of the frame in the replay, from 0. */
  readonly index: number;
  /** The game it is in, from 1. */
  readonly game: number;
}

/** The points of the chart, one run per game, and where the markers are. */
export interface WinSeries {
  /** How many frames the replay has: the chart's horizontal extent. */
  readonly count: number;
  /** The points of each game that has any, in order: a line never joins two runs. */
  readonly runs: readonly (readonly ChartPoint[])[];
  /** The index of the frame where each game starts. */
  readonly starts: readonly number[];
  /** The index of the frame where each double is offered. */
  readonly doubles: readonly number[];
}

/**
 * The most points the chart draws (spec Q004): a 5-point match has about 200 frames and
 * is never reduced; a long money session is.
 */
export const MAX_CHART_POINTS = 400;

/** The fewest points a game keeps when it is reduced: its ends and one pair of extremes. */
const MIN_RUN_POINTS = 4;

/**
 * Builds the series of a replay.
 *
 * A point is a frame that has chances; a frame without them is a gap. Points are grouped
 * by game, a game being what lies between two game starts (points before any start belong
 * to the first game), so that a line can be broken between games: a game's last frame is
 * exact and the next one starts near 50%, a jump that never happened (spec Q003).
 *
 * @param frames - One entry per frame of the replay, in order.
 * @returns The series.
 */
export function winSeries(frames: readonly ChartFrame[]): WinSeries {
  const starts: number[] = [];
  const doubles: number[] = [];
  const runs: ChartPoint[][] = [];
  frames.forEach((entry, index) => {
    if (entry.marker === "game-start") {
      starts.push(index);
    } else if (entry.marker === "double") {
      doubles.push(index);
    }
    if (entry.chances === null) {
      return;
    }
    const game = Math.max(1, starts.length);
    const point: ChartPoint = {
      index,
      game,
      win: entry.chances.win,
      gammon: entry.chances.gammon,
    };
    const run = runs.at(-1);
    if (run?.[0]?.game === game) {
      run.push(point);
    } else {
      runs.push([point]);
    }
  });
  return { count: frames.length, runs, starts, doubles };
}

function extremes(points: readonly ChartPoint[]): readonly ChartPoint[] {
  let low = points[0];
  let high = points[0];
  for (const point of points) {
    if (low !== undefined && point.win < low.win) {
      low = point;
    }
    if (high !== undefined && point.win > high.win) {
      high = point;
    }
  }
  return [low, high].filter((point) => point !== undefined);
}

function reduceRun(run: readonly ChartPoint[], limit: number): readonly ChartPoint[] {
  if (run.length <= limit) {
    return run;
  }
  const buckets = Math.max(1, Math.floor((limit - 2) / 2));
  const kept = new Set<ChartPoint>([...run.slice(0, 1), ...run.slice(-1)]);
  for (let bucket = 0; bucket < buckets; bucket += 1) {
    const from = Math.floor((bucket * run.length) / buckets);
    const to = Math.floor(((bucket + 1) * run.length) / buckets);
    for (const point of extremes(run.slice(from, to))) {
      kept.add(point);
    }
  }
  return run.filter((point) => kept.has(point));
}

/**
 * Bounds the points a long replay draws without losing its extremes (spec Q004). The
 * budget is shared among the games in proportion to their length, at least four points
 * each; a game over its share keeps, per bucket of consecutive points, the lowest and the
 * highest win chance, and always its first and last point, so no peak or trough of the win
 * line, and no game's ends, is lost. The markers and the frame count are untouched.
 *
 * @param series - A series.
 * @param budget - The most points to keep in all.
 * @returns The series itself when it fits, else one with fewer points.
 */
export function reduceSeries(
  series: WinSeries,
  budget: number = MAX_CHART_POINTS,
): WinSeries {
  const total = series.runs.reduce((sum, run) => sum + run.length, 0);
  if (total <= budget) {
    return series;
  }
  return {
    ...series,
    runs: series.runs.map((run) =>
      reduceRun(
        run,
        Math.max(MIN_RUN_POINTS, Math.floor((budget * run.length) / total)),
      ),
    ),
  };
}

/** The rectangle the chart's lines are drawn in, in the SVG's own units. */
export interface ChartPlot {
  readonly left: number;
  readonly top: number;
  readonly width: number;
  readonly height: number;
}

/**
 * The horizontal place of a frame: the first at the left edge of the plot and the last at
 * the right; a replay of one frame sits in the middle.
 *
 * @param index - The frame's index.
 * @param count - How many frames the replay has.
 * @param plot - The plot's rectangle.
 * @returns The x.
 */
export function xOfIndex(index: number, count: number, plot: ChartPlot): number {
  return count <= 1
    ? plot.left + plot.width / 2
    : plot.left + (plot.width * index) / (count - 1);
}

/**
 * The vertical place of a chance: 100% at the top of the plot, 0% at the bottom.
 *
 * @param chance - A chance from 0 to 1; anything outside is clamped.
 * @param plot - The plot's rectangle.
 * @returns The y.
 */
export function yOfChance(chance: number, plot: ChartPlot): number {
  return plot.top + (1 - Math.min(1, Math.max(0, chance))) * plot.height;
}

/**
 * The frame nearest to a horizontal place: what a click on the chart asks for.
 *
 * @param x - A place in the SVG's units; outside the plot it means the nearest end.
 * @param count - How many frames the replay has.
 * @param plot - The plot's rectangle.
 * @returns An index from 0 to `count - 1` (0 for an empty or one-frame replay).
 */
export function indexOfX(x: number, count: number, plot: ChartPlot): number {
  if (count <= 1) {
    return 0;
  }
  const index = Math.round(((x - plot.left) / plot.width) * (count - 1));
  return Math.min(count - 1, Math.max(0, index));
}

function tenth(value: number): string {
  return String(Math.round(value * 10) / 10);
}

function place(point: ChartPoint, chance: number, count: number, plot: ChartPlot) {
  return `${tenth(xOfIndex(point.index, count, plot))} ${tenth(yOfChance(chance, plot))}`;
}

/**
 * The line of one game: its win chance, or its gammon-or-better chance. A game with a
 * single point is a zero-length segment, which a round line cap draws as a dot.
 *
 * @param run - One game's points.
 * @param count - How many frames the replay has.
 * @param plot - The plot's rectangle.
 * @param chance - Which chance to draw.
 * @returns SVG path data, empty for no point.
 */
export function linePath(
  run: readonly ChartPoint[],
  count: number,
  plot: ChartPlot,
  chance: "win" | "gammon",
): string {
  const [first, ...rest] = run;
  if (first === undefined) {
    return "";
  }
  if (rest.length === 0) {
    return `M${place(first, first[chance], count, plot)}l0 0`;
  }
  return [
    `M${place(first, first[chance], count, plot)}`,
    ...rest.map((point) => `L${place(point, point[chance], count, plot)}`),
  ].join("");
}

/**
 * The band of one game: the area between 0% and its gammon-or-better chance, drawn lighter
 * under the win line.
 *
 * @param run - One game's points.
 * @param count - How many frames the replay has.
 * @param plot - The plot's rectangle.
 * @returns SVG path data of a closed shape, empty for fewer than two points.
 */
export function bandPath(
  run: readonly ChartPoint[],
  count: number,
  plot: ChartPlot,
): string {
  const first = run[0];
  const last = run.at(-1);
  if (first === undefined || last === undefined || run.length < 2) {
    return "";
  }
  return [
    `M${place(first, 0, count, plot)}`,
    ...run.map((point) => `L${place(point, point.gammon, count, plot)}`),
    `L${place(last, 0, count, plot)}Z`,
  ].join("");
}

/** The change of the win chance between two consecutive points of one game. */
export interface ChartSwing {
  readonly from: ChartPoint;
  readonly to: ChartPoint;
}

/** What a text alternative states about the chart. */
export interface ChartFacts {
  /** How many games have points. */
  readonly games: number;
  /** The first point of the replay. */
  readonly first: ChartPoint;
  /** The last point of the replay. */
  readonly last: ChartPoint;
  /** The largest change of the win chance within a game, or `null` when it never changes. */
  readonly swing: ChartSwing | null;
}

/**
 * The facts of a series (spec Q005): its first and last point and its biggest swing, the
 * largest change of the win chance between two consecutive points of one game. Between
 * games the chance resets, which is no swing; a chance of exactly 0 or 1 is a game's
 * result (BG-64: the network never says it), so the step into it is the game ending, not a
 * swing; and the earliest of equal swings wins.
 *
 * @param series - A series, not a reduced one (a reduction drops points between extremes).
 * @returns The facts, or `null` for a series with no point.
 */
export function chartFacts(series: WinSeries): ChartFacts | null {
  const first = series.runs[0]?.[0];
  const last = series.runs.at(-1)?.at(-1);
  if (first === undefined || last === undefined) {
    return null;
  }
  let swing: ChartSwing | null = null;
  let size = 0;
  for (const run of series.runs) {
    run.forEach((point, position) => {
      const before = run[position - 1];
      const result = point.win <= 0 || point.win >= 1;
      if (before !== undefined && !result && Math.abs(point.win - before.win) > size) {
        size = Math.abs(point.win - before.win);
        swing = { from: before, to: point };
      }
    });
  }
  return { games: series.runs.length, first, last, swing };
}

/**
 * The point of a frame.
 *
 * @param series - A series.
 * @param index - A frame's index.
 * @returns Its point, or `null` when the frame has no chances.
 */
export function pointAt(series: WinSeries, index: number): ChartPoint | null {
  for (const run of series.runs) {
    const point = run.find((candidate) => candidate.index === index);
    if (point !== undefined) {
      return point;
    }
  }
  return null;
}
