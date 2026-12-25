/**
 * The leaderboard's rows, order and scale (BG-71), as pure functions of the catalogue
 * (TY703, TY713): which bots are ranked, how a column sorts, and where an interval sits on
 * the bar. They show what the ratings report measured and decide nothing about the bots.
 *
 * @packageDocumentation
 */

import type { BotCatalogue, BotEntry, PubEvalRecord } from "../../shared/match";

/** One line of the table: a bot of the catalogue, and where it ranks. */
export interface LeaderboardRow {
  readonly bot: BotEntry;
  /** The place by FIBS rating from 1, or `null` for a bot without a rating. */
  readonly rank: number | null;
}

/** The columns the table sorts by. */
export type SortKey = "name" | "rating" | "matches" | "pubeval";

/** How a column sorts: its key, and whether the largest (or the A) comes first. */
export interface Sorting {
  readonly key: SortKey;
  readonly direction: "ascending" | "descending";
}

/** The first look at the table: the best rating on top. */
export const DEFAULT_SORTING: Sorting = Object.freeze({
  key: "rating",
  direction: "descending",
});

/**
 * Lists every bot of the catalogue with its rank. The rank follows the FIBS rating
 * (the highest is 1) and ignores the table's sorting; a bot without a rating has none.
 * Two bots with the same rating are ranked in the catalogue's order.
 *
 * @param catalogue - The server's catalogue.
 * @returns One row per bot, in the catalogue's order.
 */
export function toRows(catalogue: BotCatalogue): readonly LeaderboardRow[] {
  const rated = catalogue.bots
    .filter((bot) => bot.rating !== null)
    .toSorted((left, right) => (right.rating?.fibs ?? 0) - (left.rating?.fibs ?? 0));
  return catalogue.bots.map((bot) => {
    const place = rated.indexOf(bot);
    return { bot, rank: place < 0 ? null : place + 1 };
  });
}

/**
 * The results against PubEval of the bots that have some, for the common scale.
 *
 * @param catalogue - The server's catalogue.
 * @returns One record per bot measured against PubEval.
 */
export function pubevalRecords(catalogue: BotCatalogue): readonly PubEvalRecord[] {
  return catalogue.bots.flatMap((bot) => {
    const record = bot.rating?.vsPubEval;
    return record === undefined || record === null ? [] : [record];
  });
}

/** What a column compares on a row: a number, a name, or nothing for an empty cell. */
function valueOf(row: LeaderboardRow, key: SortKey): number | string | null {
  const { bot } = row;
  switch (key) {
    case "name":
      return bot.name;
    case "rating":
      return bot.rating?.fibs ?? null;
    case "matches":
      return bot.rating?.played ?? null;
    case "pubeval":
      return bot.rating?.vsPubEval?.pointsPerGame ?? null;
  }
}

/**
 * Sorts the rows by a column. Rows with nothing in the column come last in either
 * direction, and equal rows keep the catalogue's order.
 *
 * @param rows - The rows.
 * @param sorting - The column and the direction.
 * @returns A new array.
 */
export function sortRows(
  rows: readonly LeaderboardRow[],
  sorting: Sorting,
): readonly LeaderboardRow[] {
  const sign = sorting.direction === "ascending" ? 1 : -1;
  return rows.toSorted((left, right) => {
    const a = valueOf(left, sorting.key);
    const b = valueOf(right, sorting.key);
    if (a === null || b === null) {
      return a === b ? 0 : a === null ? 1 : -1;
    }
    if (typeof a === "string" && typeof b === "string") {
      return sign * a.localeCompare(b, "en");
    }
    return sign * (Number(a) - Number(b));
  });
}

/**
 * What a click on a column header does: a column already sorted flips its direction; any
 * other starts with its natural one (names from A, numbers from the largest).
 *
 * @param current - The sorting now.
 * @param key - The header that was activated.
 * @returns The sorting after it.
 */
export function nextSorting(current: Sorting, key: SortKey): Sorting {
  if (current.key === key) {
    return {
      key,
      direction: current.direction === "ascending" ? "descending" : "ascending",
    };
  }
  return { key, direction: key === "name" ? "ascending" : "descending" };
}

/** The range of the interval bars: points per game, from `min` to `max`. */
export interface Scale {
  readonly min: number;
  readonly max: number;
}

const STEP = 0.25;

/**
 * The common scale of the bars: wide enough for every interval and for zero, where PubEval
 * itself stands, rounded outward to a quarter of a point, so the bars compare.
 *
 * @param records - The results against PubEval of every bot that has some.
 * @returns The scale; from -0.25 to 0.25 when there are none.
 */
export function intervalScale(records: readonly PubEvalRecord[]): Scale {
  if (records.length === 0) {
    return { min: -STEP, max: STEP };
  }
  const min =
    Math.floor(Math.min(0, ...records.map((record) => record.low)) / STEP) * STEP;
  const max =
    Math.ceil(Math.max(0, ...records.map((record) => record.high)) / STEP) * STEP;
  // Every interval is above or below zero by at least a step, or the bar has no width.
  return { min, max: Math.max(max, min + STEP) };
}

/** Where the parts of a bar are, as percentages of its width. */
export interface BarGeometry {
  /** The interval's left edge and its width. */
  readonly left: number;
  readonly width: number;
  /** The measured value. */
  readonly point: number;
  /** Zero, PubEval's own result. */
  readonly zero: number;
}

/**
 * Places a result on the common scale.
 *
 * @param record - A bot's results against PubEval.
 * @param scale - The scale from {@link intervalScale}, which holds every interval.
 * @returns The percentages of the interval, the value and zero.
 */
export function barGeometry(record: PubEvalRecord, scale: Scale): BarGeometry {
  const span = scale.max - scale.min;
  const at = (value: number): number => ((value - scale.min) / span) * 100;
  return {
    left: at(record.low),
    width: at(record.high) - at(record.low),
    point: at(record.pointsPerGame),
    zero: at(0),
  };
}
