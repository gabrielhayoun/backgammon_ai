import type { CreateMatchRequest } from "../../shared/api";

/** Who the player plays against: the Random bot, or a friend on the same device. */
export type Opponent = CreateMatchRequest["opponent"];

/** How the games are scored: a match to a number of points, or money. */
export type Scoring = "match" | "money";

/** The new-game form as the player left it (TY710: the form's own state). */
export interface NewGameChoice {
  readonly opponent: Opponent;
  readonly format: Scoring;
  /** The text of the "Points to win" field, read only for a match. */
  readonly length: string;
  /** Whether a money game plays the Jacoby rule. */
  readonly jacoby: boolean;
}

/** A 5-point match against Random, without the Jacoby rule. */
export const DEFAULT_CHOICE: NewGameChoice = Object.freeze({
  opponent: "random",
  format: "match",
  length: "5",
  jacoby: false,
});

/** The longest match the server accepts (the contract's `MatchToPoints.length`). */
const MAX_LENGTH = 64;

const LENGTH_ERROR = `Choose a whole number of points from 1 to ${String(MAX_LENGTH)}.`;

const WHOLE_NUMBER = /^\s*\d+\s*$/;

/** The length typed in the form, read. */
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

/** The request the form makes, or why it cannot. */
export type NewGameRequest =
  | { readonly ok: true; readonly request: CreateMatchRequest }
  | { readonly ok: false; readonly error: string };

/**
 * Turns the form into the body of `POST /api/v1/matches`.
 *
 * No difficulty is chosen yet: the bot plays at its default, which only a bot with
 * levels, such as Claude, has (BG-65; the picker of BG-68 lets the guest choose).
 *
 * @param choice - The form's state.
 * @returns The request, or the sentence that says what to fix.
 */
export function toCreateMatchRequest(choice: NewGameChoice): NewGameRequest {
  if (choice.format === "money") {
    return {
      ok: true,
      request: {
        opponent: choice.opponent,
        format: { type: "money", jacoby: choice.jacoby },
        difficulty: null,
      },
    };
  }
  const length = parseMatchLength(choice.length);
  return length.ok
    ? {
        ok: true,
        request: {
          opponent: choice.opponent,
          format: { type: "match", length: length.length },
          difficulty: null,
        },
      }
    : length;
}
