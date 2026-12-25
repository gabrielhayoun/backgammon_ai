import type { BotRating, Difficulty, RatingsRun } from "../match";

const MINUS = "−";

/**
 * Writes points per game with its sign and two decimals.
 *
 * @param value - Points per game, or an end of its interval.
 * @returns Such as `+0.19` or `−0.80` (with a real minus sign).
 */
export function signedPoints(value: number): string {
  return `${value < 0 ? MINUS : "+"}${Math.abs(value).toFixed(2)}`;
}

/**
 * Says a bot's rating as text (BG-68): the rating, its record, and its results against
 * PubEval when it has them.
 *
 * @param rating - A bot's entry in the ratings report.
 * @returns Such as `Rating 1459 (won 150 of 300 rated matches). Against PubEval: +0.19
 *   points a game (95% range +0.12 to +0.26).`
 */
export function ratingText(rating: BotRating): string {
  const record = `Rating ${String(Math.round(rating.fibs))} (won ${String(rating.won)} of ${String(rating.played)} rated matches).`;
  const { vsPubEval } = rating;
  return vsPubEval === null
    ? record
    : `${record} Against PubEval: ${signedPoints(vsPubEval.pointsPerGame)} points a game (95% range ${signedPoints(vsPubEval.low)} to ${signedPoints(vsPubEval.high)}).`;
}

/**
 * Says what the ratings are and rest on, once for the whole list (spec Q009).
 *
 * @param run - The run the catalogue's ratings come from.
 * @returns A sentence: relative, between these bots only, how the matches were played, the
 *   start of 1500 and the run's size and date.
 */
export function ratingsNote(run: RatingsRun): string {
  const cube = run.cube ? "with" : "without";
  return `Ratings compare these bots with each other only, never with people: each came from ${String(run.matchLength)}-point matches played ${cube} the doubling cube, every bot starting at 1500. The run of ${run.asOf} rated ${String(run.matches)} matches, ${String(run.matchesPerPair)} for each pair of bots.`;
}

const NAMES: Readonly<Record<Difficulty, string>> = Object.freeze({
  easy: "Easy",
  medium: "Medium",
  hard: "Hard",
});

/**
 * The name of a difficulty, for the choice's label.
 *
 * @param difficulty - A level.
 * @returns Its name, with a capital.
 */
export function difficultyName(difficulty: Difficulty): string {
  return NAMES[difficulty];
}

/** What a level means, under the choice. */
export const DIFFICULTY_NOTE =
  "A higher level thinks longer before each play: it plays better, and takes longer.";

/** Said in a bot's description while the catalogue lists it as not available. */
export const UNAVAILABLE_NOTE = "Not available right now.";

/** Said under the hot-seat entry. */
export const HOT_SEAT_NOTE = "Take turns at one screen: you play both sides.";
