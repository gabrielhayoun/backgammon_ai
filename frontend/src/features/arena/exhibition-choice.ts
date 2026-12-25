import type { Side } from "../../domain/board";
import type { StartExhibitionRequest } from "../../shared/api";
import type { BotCatalogue, BotEntry, Difficulty } from "../../shared/match";
import { parseMatchLength, type Scoring } from "../../shared/match-setup";

/** What the guest chose for one seat: a bot, and a level when it has levels. */
export interface SeatChoice {
  /** The bot chosen, or `null` before the guest chooses: the default of the seat. */
  readonly id: string | null;
  /** The level chosen, or `null` for the bot's default. */
  readonly difficulty: Difficulty | null;
}

/**
 * The arena form as the guest left it (TY710: the form's own state). It holds what the
 * guest chose, not what is in force: the bot in force depends on the catalogue, which
 * arrives later and can change, so {@link chosenSeats} derives it (TY713).
 */
export interface ExhibitionChoice {
  readonly white: SeatChoice;
  readonly black: SeatChoice;
  readonly format: Scoring;
  /** The text of the "Points to win" field, read only for a match. */
  readonly length: string;
  /** Whether a money game plays the Jacoby rule. */
  readonly jacoby: boolean;
}

/** What the guest can do to the form (TY715). */
export type ExhibitionAction =
  | { readonly type: "choose-bot"; readonly side: Side; readonly id: string }
  | {
      readonly type: "choose-difficulty";
      readonly side: Side;
      readonly difficulty: Difficulty;
    }
  | { readonly type: "choose-format"; readonly format: Scoring }
  | { readonly type: "set-length"; readonly text: string }
  | { readonly type: "set-jacoby"; readonly jacoby: boolean };

/** A 1-point match, which takes a few minutes at the arena's pace, with nobody chosen. */
export const FIRST_CHOICE: ExhibitionChoice = Object.freeze({
  white: { id: null, difficulty: null },
  black: { id: null, difficulty: null },
  format: "match",
  length: "1",
  jacoby: false,
});

/**
 * The form's reducer.
 *
 * @param choice - The form as it is.
 * @param action - What the guest did.
 * @returns The form after it.
 */
export function exhibitionReducer(
  choice: ExhibitionChoice,
  action: ExhibitionAction,
): ExhibitionChoice {
  switch (action.type) {
    case "choose-bot":
      return { ...choice, [action.side]: { id: action.id, difficulty: null } };
    case "choose-difficulty":
      return {
        ...choice,
        [action.side]: { ...choice[action.side], difficulty: action.difficulty },
      };
    case "choose-format":
      return { ...choice, format: action.format };
    case "set-length":
      return { ...choice, length: action.text };
    case "set-jacoby":
      return { ...choice, jacoby: action.jacoby };
  }
}

/** A seat's bot in force, with the level it plays at. */
export interface ChosenSeat {
  readonly bot: BotEntry;
  /** The level in force; `null` for a bot without levels. */
  readonly difficulty: Difficulty | null;
}

function seatOf(
  choice: SeatChoice,
  available: readonly BotEntry[],
  fallback: number,
): ChosenSeat | null {
  const bot =
    (choice.id === null
      ? undefined
      : available.find((entry) => entry.id === choice.id)) ??
    available[fallback] ??
    available[0];
  if (bot === undefined) {
    return null;
  }
  const level =
    choice.difficulty !== null && bot.difficulties.includes(choice.difficulty)
      ? choice.difficulty
      : bot.defaultDifficulty;
  return { bot, difficulty: level };
}

/**
 * Finds the bots in force. A chosen bot stays while the catalogue lists it as available;
 * one that is gone, is unavailable, or was never chosen gives way to the first available
 * bot for White and the second for Black (the same one when only one is available: a bot
 * may play itself). The level is the chosen one if the bot offers it, else its default.
 *
 * @param choice - The form.
 * @param catalogue - The catalogue, or `null` while it is loading or failed.
 * @returns The two seats, each `null` when there is no bot to play: no catalogue yet, or
 *   no bot available.
 */
export function chosenSeats(
  choice: ExhibitionChoice,
  catalogue: BotCatalogue | null,
): Readonly<Record<Side, ChosenSeat | null>> {
  const available = catalogue?.bots.filter((bot) => bot.available) ?? [];
  return {
    white: seatOf(choice.white, available, 0),
    black: seatOf(choice.black, available, 1),
  };
}

/** What the form says when it is asked to start with a seat empty. */
export const NO_BOT_ERROR = "Choose a bot for each side.";

/** The request the form makes, or why it cannot. */
export type ExhibitionRequest =
  | { readonly ok: true; readonly request: StartExhibitionRequest }
  | { readonly ok: false; readonly error: string };

/**
 * Turns the form into the body of `POST /api/v1/arena/matches`: both bots, the format and
 * both levels, which the contract wants always (`null` for a bot without levels).
 *
 * @param choice - The form's state.
 * @param seats - The bots in force, from {@link chosenSeats}.
 * @returns The request, or the sentence that says what to fix.
 */
export function toStartExhibitionRequest(
  choice: ExhibitionChoice,
  seats: Readonly<Record<Side, ChosenSeat | null>>,
): ExhibitionRequest {
  const { white, black } = seats;
  if (white === null || black === null) {
    return { ok: false, error: NO_BOT_ERROR };
  }
  const seatFields = {
    white: white.bot.id,
    black: black.bot.id,
    white_difficulty: white.difficulty,
    black_difficulty: black.difficulty,
  };
  if (choice.format === "money") {
    return {
      ok: true,
      request: { ...seatFields, format: { type: "money", jacoby: choice.jacoby } },
    };
  }
  const length = parseMatchLength(choice.length);
  return length.ok
    ? {
        ok: true,
        request: { ...seatFields, format: { type: "match", length: length.length } },
      }
    : length;
}
