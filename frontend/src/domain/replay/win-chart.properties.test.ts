import fc from "fast-check";
import { describe, expect, it } from "vitest";

import {
  type ChartFrame,
  type ChartPlot,
  indexOfX,
  reduceSeries,
  winSeries,
  xOfIndex,
} from "./win-chart";

const frameArb: fc.Arbitrary<ChartFrame> = fc.record({
  chances: fc.option(
    fc.record({
      win: fc.double({ min: 0, max: 1, noNaN: true }),
      gammon: fc.double({ min: 0, max: 1, noNaN: true }),
    }),
    { nil: null },
  ),
  marker: fc.option(fc.constantFrom("game-start" as const, "double" as const), {
    nil: null,
  }),
});

const framesArb = fc.array(frameArb, { maxLength: 400 });
const budgetArb = fc.integer({ min: 4, max: 120 });

describe("reduceSeries (properties)", () => {
  it("keeps points of the series, in order", () => {
    fc.assert(
      fc.property(framesArb, budgetArb, (frames, budget) => {
        const series = winSeries(frames);
        const indexes = new Set(series.runs.flat().map((point) => point.index));
        const kept = reduceSeries(series, budget).runs.flat();
        for (const point of kept) {
          expect(indexes.has(point.index)).toBe(true);
        }
        expect(kept.map((point) => point.index)).toEqual(
          [...kept.map((point) => point.index)].sort((a, b) => a - b),
        );
      }),
    );
  });

  it("never loses a game's first, last, lowest or highest win chance", () => {
    fc.assert(
      fc.property(framesArb, budgetArb, (frames, budget) => {
        const series = winSeries(frames);
        const reduced = reduceSeries(series, budget);
        expect(reduced.runs).toHaveLength(series.runs.length);
        series.runs.forEach((run, position) => {
          const kept = reduced.runs[position] ?? [];
          const wins = run.map((point) => point.win);
          expect(kept[0]).toEqual(run[0]);
          expect(kept.at(-1)).toEqual(run.at(-1));
          expect(Math.max(...kept.map((point) => point.win))).toBe(Math.max(...wins));
          expect(Math.min(...kept.map((point) => point.win))).toBe(Math.min(...wins));
        });
      }),
    );
  });

  it("is bounded by the budget, or by four points a game", () => {
    fc.assert(
      fc.property(framesArb, budgetArb, (frames, budget) => {
        const series = winSeries(frames);
        const kept = reduceSeries(series, budget).runs.flat().length;
        expect(kept).toBeLessThanOrEqual(Math.max(budget, 4 * series.runs.length));
      }),
    );
  });
});

describe("the scales (properties)", () => {
  const plotArb: fc.Arbitrary<ChartPlot> = fc.record({
    left: fc.integer({ min: 0, max: 100 }),
    top: fc.integer({ min: 0, max: 100 }),
    width: fc.integer({ min: 50, max: 1000 }),
    height: fc.integer({ min: 50, max: 1000 }),
  });

  it("finds the frame an x was made from, for any plot and length", () => {
    fc.assert(
      fc.property(
        plotArb,
        fc.integer({ min: 1, max: 500 }),
        fc.nat(),
        (plot, count, seed) => {
          const index = seed % count;
          expect(indexOfX(xOfIndex(index, count, plot), count, plot)).toBe(index);
        },
      ),
    );
  });

  it("always finds a frame of the replay", () => {
    fc.assert(
      fc.property(
        plotArb,
        fc.integer({ min: 0, max: 500 }),
        fc.double({ min: -5000, max: 5000, noNaN: true }),
        (plot, count, x) => {
          const index = indexOfX(x, count, plot);
          expect(index).toBeGreaterThanOrEqual(0);
          expect(index).toBeLessThanOrEqual(Math.max(0, count - 1));
        },
      ),
    );
  });
});
