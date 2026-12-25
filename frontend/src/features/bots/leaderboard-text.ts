/**
 * The words of the leaderboard (BG-71): its columns, the sorted-by announcement and the
 * text that says how the numbers were made. Pure functions of what the server sent
 * (TY703).
 *
 * @packageDocumentation
 */

import type { BotRating, PubEvalRecord } from "../../shared/match";
import { signedPoints } from "../../shared/match-setup";
import type { SortKey, Sorting } from "./leaderboard";

/** The column headers, by the key that sorts them. */
export const COLUMN_NAMES: Readonly<Record<SortKey, string>> = Object.freeze({
  name: "Bot",
  rating: "Rating",
  matches: "Rated matches",
  pubeval: "Points per game against PubEval",
});

const ORDERS: Readonly<
  Record<SortKey, Readonly<Record<Sorting["direction"], string>>>
> = Object.freeze({
  name: { ascending: "A to Z", descending: "Z to A" },
  rating: { ascending: "lowest first", descending: "highest first" },
  matches: { ascending: "fewest first", descending: "most first" },
  pubeval: { ascending: "lowest first", descending: "highest first" },
});

/**
 * Announces the table's order after a header was activated.
 *
 * @param sorting - The sorting now.
 * @returns Such as `Sorted by Rating, highest first.`
 */
export function sortedByText(sorting: Sorting): string {
  return `Sorted by ${COLUMN_NAMES[sorting.key]}, ${ORDERS[sorting.key][sorting.direction]}.`;
}

/** Said in a rating cell of a bot that is not in the ratings report. */
export const NOT_RATED = "Not rated";

/** Said in a PubEval cell of a bot that was not measured against it. */
export const NOT_MEASURED = "Not measured";

/**
 * Says the rating cell.
 *
 * @param rating - The bot's entry in the report, if it has one.
 * @returns The FIBS rating, rounded, or `Not rated`.
 */
export function ratingCell(rating: BotRating | null): string {
  return rating === null ? NOT_RATED : String(Math.round(rating.fibs));
}

/**
 * Says the matches cell.
 *
 * @param rating - The bot's entry in the report, if it has one.
 * @returns Such as `300 (150 won)`, or a dash for a bot without a rating.
 */
export function matchesCell(rating: BotRating | null): string {
  return rating === null ? "—" : `${String(rating.played)} (${String(rating.won)} won)`;
}

/**
 * Says the value of the PubEval cell.
 *
 * @param record - The bot's results against PubEval.
 * @returns Such as `+0.19`.
 */
export function pubevalValue(record: PubEvalRecord): string {
  return signedPoints(record.pointsPerGame);
}

/**
 * Says the interval of the PubEval cell.
 *
 * @param record - The bot's results against PubEval.
 * @returns Such as `(95% range +0.12 to +0.26)`.
 */
export function pubevalRange(record: PubEvalRecord): string {
  return `(95% range ${signedPoints(record.low)} to ${signedPoints(record.high)})`;
}

/**
 * Says the PubEval cell.
 *
 * @param record - The bot's results against PubEval, if it has some.
 * @returns Such as `+0.19 (95% range +0.12 to +0.26)`, or `Not measured`.
 */
export function pubevalCell(record: PubEvalRecord | null): string {
  return record === null
    ? NOT_MEASURED
    : `${pubevalValue(record)} ${pubevalRange(record)}`;
}

/**
 * Says how the PubEval column was made.
 *
 * @param games - The most games any bot's figures come from, or `null` for none.
 * @returns A sentence: duplicate-dice, cubeless single money games, with the sign and the
 *   interval.
 */
export function pubevalNote(games: number | null): string {
  const size =
    games === null ? "" : ` Each figure comes from up to ${String(games)} games.`;
  return `Points per game against PubEval are measured in single money games without the doubling cube, played in pairs with the same dice for both sides; a positive number means the bot beats PubEval, and the range is the 95% interval.${size}`;
}
