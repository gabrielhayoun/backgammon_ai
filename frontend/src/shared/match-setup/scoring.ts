import type { ScoringPreference } from "../preferences";

/** How the games are scored: a match to a number of points, or money. */
export type Scoring = ScoringPreference;

/** The longest match the server accepts (the contract's `MatchToPoints.length`). */
const MAX_LENGTH = 64;

const LENGTH_ERROR = `Choose a whole number of points from 1 to ${String(MAX_LENGTH)}.`;

const WHOLE_NUMBER = /^\s*\d+\s*$/;

/** The length typed in a form, read. */
export type MatchLengthResult =
  | { readonly ok: true; readonly length: number }
  | { readonly ok: false; readonly error: string };

/**
 * Reads the match length the player typed.
 *
 * @param text - The field's text.
 * @returns The length, a whole number from 1 to 64, or the sentence that says why not.
 */
export function parseMatchLength(text: string): MatchLengthResult {
  const length = WHOLE_NUMBER.test(text) ? Number(text) : Number.NaN;
  return length >= 1 && length <= MAX_LENGTH
    ? { ok: true, length }
    : { ok: false, error: LENGTH_ERROR };
}
