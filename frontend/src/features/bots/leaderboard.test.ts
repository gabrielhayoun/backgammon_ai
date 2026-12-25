import { describe, expect, it } from "vitest";

import { toBotCatalogue } from "../../shared/match";
import {
  claudeCatalogue,
  ladderBot,
  ladderCatalogue,
  rating,
} from "../../test/bot-catalogue";
import {
  barGeometry,
  DEFAULT_SORTING,
  intervalScale,
  nextSorting,
  pubevalRecords,
  sortRows,
  toRows,
} from "./leaderboard";

const LADDER = toBotCatalogue(ladderCatalogue());
const WITH_CLAUDE = toBotCatalogue(claudeCatalogue());

const ids = (rows: ReturnType<typeof toRows>) => rows.map((row) => row.bot.id);

describe("toRows", () => {
  it("ranks by FIBS rating, the highest first, and leaves a bot without a rating unranked", () => {
    const rows = toRows(LADDER);

    expect(rows.map((row) => [row.bot.id, row.rank])).toEqual([
      ["bot-random", 3],
      ["bot-heuristic", 2],
      ["bot-td-0ply", 1],
      ["bot-td-1ply", null],
    ]);
  });

  it("lists every bot of the catalogue, rated or not, in its order", () => {
    expect(ids(toRows(WITH_CLAUDE))).toEqual(WITH_CLAUDE.bots.map((bot) => bot.id));
    expect(toRows(WITH_CLAUDE).filter((row) => row.rank === null)).toHaveLength(4);
  });

  it("ranks two bots with the same rating in the catalogue's order", () => {
    const wire = ladderCatalogue();
    const tied = toBotCatalogue({
      ...wire,
      bots: [
        ladderBot("bot-a", 1, { rating: rating(1500, 10, 5) }),
        ladderBot("bot-b", 2, { rating: rating(1500, 10, 5) }),
      ],
    });

    expect(toRows(tied).map((row) => row.rank)).toEqual([1, 2]);
  });

  it("is empty for an empty catalogue", () => {
    expect(toRows({ bots: [], run: null })).toEqual([]);
  });
});

describe("sortRows", () => {
  const rows = toRows(LADDER);

  it("puts the best rating on top by default, and the unrated last", () => {
    expect(ids(sortRows(rows, DEFAULT_SORTING))).toEqual([
      "bot-td-0ply",
      "bot-heuristic",
      "bot-random",
      "bot-td-1ply",
    ]);
  });

  it("keeps the unrated last when the rating is sorted the other way", () => {
    expect(ids(sortRows(rows, { key: "rating", direction: "ascending" }))).toEqual([
      "bot-random",
      "bot-heuristic",
      "bot-td-0ply",
      "bot-td-1ply",
    ]);
  });

  it("sorts by name, both ways", () => {
    expect(ids(sortRows(rows, { key: "name", direction: "ascending" }))).toEqual([
      "bot-heuristic",
      "bot-random",
      "bot-td-0ply",
      "bot-td-1ply",
    ]);
    expect(ids(sortRows(rows, { key: "name", direction: "descending" }))[0]).toBe(
      "bot-td-1ply",
    );
  });

  it("sorts by rated matches, with ties in the catalogue's order", () => {
    expect(ids(sortRows(rows, { key: "matches", direction: "descending" }))).toEqual([
      "bot-random",
      "bot-heuristic",
      "bot-td-0ply",
      "bot-td-1ply",
    ]);
  });

  it("sorts by points per game against PubEval, and puts the bots never measured last, in the catalogue's order", () => {
    const wire = ladderCatalogue();
    const catalogue = toBotCatalogue({
      ...wire,
      bots: [
        ...wire.bots,
        ladderBot("bot-pubeval", 5, { rating: rating(1400, 300, 100, null) }),
      ],
    });

    expect(
      ids(sortRows(toRows(catalogue), { key: "pubeval", direction: "descending" })),
    ).toEqual([
      "bot-heuristic",
      "bot-td-0ply",
      "bot-random",
      "bot-td-1ply",
      "bot-pubeval",
    ]);
    expect(
      ids(sortRows(toRows(catalogue), { key: "pubeval", direction: "ascending" })),
    ).toEqual([
      "bot-random",
      "bot-heuristic",
      "bot-td-0ply",
      "bot-td-1ply",
      "bot-pubeval",
    ]);
  });

  it("does not change its input", () => {
    const before = ids(rows);

    sortRows(rows, { key: "name", direction: "descending" });

    expect(ids(rows)).toEqual(before);
  });
});

describe("nextSorting", () => {
  it("flips the direction of the column already sorted", () => {
    expect(nextSorting(DEFAULT_SORTING, "rating")).toEqual({
      key: "rating",
      direction: "ascending",
    });
    expect(nextSorting({ key: "rating", direction: "ascending" }, "rating")).toEqual(
      DEFAULT_SORTING,
    );
  });

  it("starts another column from its natural end: names from A, numbers from the largest", () => {
    expect(nextSorting(DEFAULT_SORTING, "name")).toEqual({
      key: "name",
      direction: "ascending",
    });
    expect(nextSorting(DEFAULT_SORTING, "pubeval")).toEqual({
      key: "pubeval",
      direction: "descending",
    });
    expect(nextSorting(DEFAULT_SORTING, "matches")).toEqual({
      key: "matches",
      direction: "descending",
    });
  });
});

describe("pubevalRecords", () => {
  it("keeps the results of the bots measured against PubEval only", () => {
    expect(pubevalRecords(WITH_CLAUDE).map((record) => record.pointsPerGame)).toEqual([
      -0.8, 0.19, 0.19,
    ]);
  });
});

describe("intervalScale", () => {
  const record = (low: number, high: number) => ({
    games: 100,
    pointsPerGame: (low + high) / 2,
    low,
    high,
  });

  it("holds every interval and zero, rounded outward to a quarter of a point", () => {
    expect(intervalScale([record(-0.9, -0.7), record(0.12, 0.26)])).toEqual({
      min: -1,
      max: 0.5,
    });
  });

  it("includes zero when every interval is on one side of it", () => {
    expect(intervalScale([record(0.3, 0.4)])).toEqual({ min: 0, max: 0.5 });
    expect(intervalScale([record(-0.4, -0.3)])).toEqual({ min: -0.5, max: 0 });
  });

  it("has a range of its own when there is nothing to show, and never a zero width", () => {
    expect(intervalScale([])).toEqual({ min: -0.25, max: 0.25 });
    expect(intervalScale([record(0, 0)])).toEqual({ min: 0, max: 0.25 });
  });
});

describe("barGeometry", () => {
  it("places the interval, the value and zero as percentages of the scale", () => {
    const geometry = barGeometry(
      { games: 100, pointsPerGame: 0.25, low: 0, high: 0.5 },
      { min: -0.5, max: 0.5 },
    );

    expect(geometry).toEqual({ left: 50, width: 50, point: 75, zero: 50 });
  });

  it("stays within the bar for every interval the scale was made for", () => {
    const records = pubevalRecords(WITH_CLAUDE);
    const scale = intervalScale(records);

    for (const record of records) {
      const { left, width } = barGeometry(record, scale);
      expect(left).toBeGreaterThanOrEqual(0);
      expect(left + width).toBeLessThanOrEqual(100);
    }
  });
});
