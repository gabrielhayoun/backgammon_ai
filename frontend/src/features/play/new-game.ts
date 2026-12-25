import type { CreateMatchRequest } from "../../shared/api";
import type { BotCatalogue, BotEntry, Difficulty } from "../../shared/match";
import {
  DEFAULT_NEW_GAME,
  type NewGamePreferences,
  type OpponentPreference,
  type ScoringPreference,
} from "../../shared/preferences";

/** How the games are scored: a match to a number of points, or money. */
export type Scoring = ScoringPreference;

/**
 * The new-game form as the guest left it (TY710: the form's own state). It holds what the
 * guest chose, not what is in force: the opponent in force depends on the catalogue, which
 * arrives later and can change, so {@link chosenOpponent} derives it (TY713).
 */
export interface NewGameChoice {
  /** The opponent chosen, or `null` before the guest chooses: the first available bot. */
  readonly opponent: OpponentPreference | null;
  /** The level chosen for a bot that has levels, or `null` for the bot's default. */
  readonly difficulty: Difficulty | null;
  readonly format: Scoring;
  /** The text of the "Points to win" field, read only for a match. */
  readonly length: string;
  /** Whether a money game plays the Jacoby rule. */
  readonly jacoby: boolean;
}

/** What the guest can do to the form (TY715). */
export type NewGameAction =
  | { readonly type: "choose-bot"; readonly id: string }
  | { readonly type: "choose-hot-seat" }
  | { readonly type: "choose-difficulty"; readonly difficulty: Difficulty }
  | { readonly type: "choose-format"; readonly format: Scoring }
  | { readonly type: "set-length"; readonly text: string }
  | { readonly type: "set-jacoby"; readonly jacoby: boolean };

/**
 * The form's reducer.
 *
 * @param choice - The form as it is.
 * @param action - What the guest did.
 * @returns The form after it.
 */
export function newGameReducer(
  choice: NewGameChoice,
  action: NewGameAction,
): NewGameChoice {
  switch (action.type) {
    case "choose-bot":
      return { ...choice, opponent: { kind: "bot", id: action.id } };
    case "choose-hot-seat":
      return { ...choice, opponent: { kind: "hot_seat" } };
    case "choose-difficulty":
      return { ...choice, difficulty: action.difficulty };
    case "choose-format":
      return { ...choice, format: action.format };
    case "set-length":
      return { ...choice, length: action.text };
    case "set-jacoby":
      return { ...choice, jacoby: action.jacoby };
  }
}

/**
 * The form as the preferences remember it: a 5-point match against the first available
 * bot until the guest has played.
 *
 * @param remembered - What the preferences hold.
 * @returns The form's first state.
 */
export function choiceFromPreferences(
  remembered: NewGamePreferences = DEFAULT_NEW_GAME,
): NewGameChoice {
  return {
    opponent: remembered.opponent,
    difficulty: remembered.difficulty,
    format: remembered.format,
    length: String(remembered.length),
    jacoby: remembered.jacoby,
  };
}

/** The opponent in force: two players on this device, or a bot at a level. */
export type ChosenOpponent =
  | { readonly kind: "hot_seat" }
  | {
      readonly kind: "bot";
      readonly bot: BotEntry;
      /** The level in force; `null` for a bot without levels. */
      readonly difficulty: Difficulty | null;
    };

/**
 * Finds the opponent in force. Hot-seat stays. A chosen bot stays while the catalogue
 * lists it as available; a bot that is gone, is unavailable, or was never chosen gives way
 * to the first available bot, which is the first rung while it is available. The level is
 * the chosen one if the bot offers it, else the bot's default.
 *
 * @param choice - The form.
 * @param catalogue - The catalogue, or `null` while it is loading or failed.
 * @returns The opponent, or `null` when there is none to play: no catalogue yet, or no bot
 *   available.
 */
export function chosenOpponent(
  choice: NewGameChoice,
  catalogue: BotCatalogue | null,
): ChosenOpponent | null {
  if (choice.opponent?.kind === "hot_seat") {
    return { kind: "hot_seat" };
  }
  const available = catalogue?.bots.filter((bot) => bot.available) ?? [];
  const wanted = choice.opponent;
  const bot =
    (wanted === null ? undefined : available.find((entry) => entry.id === wanted.id)) ??
    available[0];
  if (bot === undefined) {
    return null;
  }
  const level =
    choice.difficulty !== null && bot.difficulties.includes(choice.difficulty)
      ? choice.difficulty
      : bot.defaultDifficulty;
  return { kind: "bot", bot, difficulty: level };
}

/** The longest match the server accepts (the contract's `MatchToPoints.length`). */
const MAX_LENGTH = 64;

const LENGTH_ERROR = `Choose a whole number of points from 1 to ${String(MAX_LENGTH)}.`;

/** What the form says when it is asked to start with no opponent in force. */
export const NO_OPPONENT_ERROR = "Choose who to play.";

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
 * Turns the form into the body of `POST /api/v1/matches`: the bot's id (or `hot_seat`),
 * the format and the level in force, which the contract wants always (`null` for a bot
 * without levels and for hot-seat).
 *
 * @param choice - The form's state.
 * @param chosen - The opponent in force, from {@link chosenOpponent}.
 * @returns The request, or the sentence that says what to fix.
 */
export function toCreateMatchRequest(
  choice: NewGameChoice,
  chosen: ChosenOpponent,
): NewGameRequest {
  const opponent = chosen.kind === "hot_seat" ? "hot_seat" : chosen.bot.id;
  const difficulty = chosen.kind === "hot_seat" ? null : chosen.difficulty;
  if (choice.format === "money") {
    return {
      ok: true,
      request: {
        opponent,
        format: { type: "money", jacoby: choice.jacoby },
        difficulty,
      },
    };
  }
  const length = parseMatchLength(choice.length);
  return length.ok
    ? {
        ok: true,
        request: {
          opponent,
          format: { type: "match", length: length.length },
          difficulty,
        },
      }
    : length;
}

/**
 * What a game that started leaves in the preferences (spec Q006): the opponent and level
 * in force, the format, the length when it is valid and the Jacoby choice. A bot without
 * levels leaves the remembered level as it was.
 *
 * @param choice - The form's state.
 * @param chosen - The opponent in force.
 * @returns The preferences to keep.
 */
export function toPreferences(
  choice: NewGameChoice,
  chosen: ChosenOpponent,
): NewGamePreferences {
  const length = parseMatchLength(choice.length);
  return {
    opponent:
      chosen.kind === "hot_seat"
        ? { kind: "hot_seat" }
        : { kind: "bot", id: chosen.bot.id },
    difficulty:
      chosen.kind === "bot" && chosen.difficulty !== null
        ? chosen.difficulty
        : choice.difficulty,
    format: choice.format,
    length: length.ok ? length.length : DEFAULT_NEW_GAME.length,
    jacoby: choice.jacoby,
  };
}
