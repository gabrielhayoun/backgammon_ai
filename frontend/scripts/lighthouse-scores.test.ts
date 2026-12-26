import { describe, expect, it } from "vitest";

import {
  BUDGET,
  median,
  misses,
  type PageResult,
  renderTable,
  type Run,
  summarise,
} from "./lighthouse-scores";

function run(performance: number, accessibility = 100, lcp = 1000): Run {
  return {
    scores: { performance, accessibility },
    metrics: { lcp, tbt: 0, cls: 0 },
    failedAudits: performance < 90 ? [`audit-${String(performance)}`] : [],
  };
}

describe("median", () => {
  it("is the middle of an odd count, whatever the order", () => {
    expect(median([93, 88, 91])).toBe(91);
  });

  it("is the mean of the two in the middle of an even count", () => {
    expect(median([80, 100, 90, 92])).toBe(91);
  });

  it("refuses no runs", () => {
    expect(() => median([])).toThrow(RangeError);
  });
});

describe("summarise", () => {
  it("takes the median of each score, so that one slow run does not fail a page", () => {
    const result = summarise("landing", "mobile", [run(97), run(62), run(95)]);

    expect(result.scores.performance).toBe(95);
    expect(result.runs).toBe(3);
  });

  it("reports the metrics and failed audits of the run that has the median performance", () => {
    const result = summarise("replay", "mobile", [
      run(70, 100, 3000),
      run(85, 100, 2000),
      run(99, 100, 1000),
    ]);

    expect(result.scores.performance).toBe(85);
    expect(result.metrics.lcp).toBe(2000);
    expect(result.failedAudits).toEqual(["audit-85"]);
  });

  it("is the one run when there is one", () => {
    expect(summarise("play", "desktop", [run(91, 96)]).scores).toEqual({
      performance: 91,
      accessibility: 96,
    });
  });

  it("refuses a page with no run", () => {
    expect(() => summarise("play", "desktop", [])).toThrow(RangeError);
  });
});

describe("misses", () => {
  const page = (performance: number, accessibility: number): PageResult =>
    summarise("page", "mobile", [run(performance, accessibility)]);

  it("passes a page at its budget exactly", () => {
    expect(misses(page(BUDGET.performance, BUDGET.accessibility))).toEqual([]);
  });

  it("names each score that is under", () => {
    expect(misses(page(89, 94))).toEqual([
      "performance 89 is under 90",
      "accessibility 94 is under 95",
    ]);
  });

  it("names the one that is under, only", () => {
    expect(misses(page(100, 94))).toEqual(["accessibility 94 is under 95"]);
  });
});

describe("renderTable", () => {
  it("has a row for each page and form factor, with a miss marked", () => {
    const table = renderTable([
      summarise("landing", "mobile", [run(100)]),
      summarise("replay", "mobile", [run(82, 100, 3456.7)]),
    ]);

    expect(table.split("\n")).toEqual([
      "| page | form factor | performance | accessibility | LCP ms | TBT ms | CLS | budget |",
      "|---|---|---|---|---|---|---|---|",
      "| landing | mobile | 100 | 100 | 1000 | 0 | 0.000 | ok |",
      "| replay | mobile | 82 | 100 | 3457 | 0 | 0.000 | **miss** |",
    ]);
  });
});
