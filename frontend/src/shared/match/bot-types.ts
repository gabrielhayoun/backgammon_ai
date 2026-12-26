/**
 * The built-in bots as the client knows them (BG-68): read-only domain types for what
 * `GET /api/v1/bots` lists, built only by `toBotCatalogue` from a value the generated Zod
 * schema has parsed (TY300, TY405). The server decides which bots exist, in what order,
 * which levels they offer and whether they can play now; nothing here names a bot.
 *
 * @packageDocumentation
 */

import type { UserId } from "../api/wire-ids";
import type { BotCommentary, Difficulty } from "../api/generated/types.gen";

export type { BotCommentary, Difficulty };

/** A bot's results against PubEval in single money games without the cube. */
export interface PubEvalRecord {
  /** The duplicate-dice games the figures come from. */
  readonly games: number;
  /** The bot's points per game against PubEval. */
  readonly pointsPerGame: number;
  /** The 95% interval of `pointsPerGame`. */
  readonly low: number;
  readonly high: number;
}

/** A bot's entry in the offline ratings report. */
export interface BotRating {
  /** The FIBS rating, relative to the other bots of the report, which start at 1500. */
  readonly fibs: number;
  /** The rated matches behind the rating, and how many the bot won. */
  readonly played: number;
  readonly won: number;
  /** Against PubEval; `null` for PubEval itself and for a bot never measured against it. */
  readonly vsPubEval: PubEvalRecord | null;
}

/** The rating run behind the ratings: its date and its size. */
export interface RatingsRun {
  /** The date of the run, as the report writes it (`2026-12-25`). */
  readonly asOf: string;
  /** The points each rated match was played to. */
  readonly matchLength: number;
  /** The matches rated over all pairs, and the matches each pair played. */
  readonly matches: number;
  readonly matchesPerPair: number;
  /** Whether the matches were played with the doubling cube. */
  readonly cube: boolean;
}

/** A bot to play, as the page lists it. */
export interface BotEntry {
  /** What a match request names as its opponent. */
  readonly id: UserId;
  readonly name: string;
  /** One line about how the bot plays. */
  readonly summary: string;
  /** The place on the ladder, from 1; the list is in this order. */
  readonly rung: number;
  /** Whether a match can be started against the bot now. */
  readonly available: boolean;
  /** The levels a match may choose, the easiest first; empty for a bot without levels. */
  readonly difficulties: readonly Difficulty[];
  /** The level the bot plays at when none is chosen; `null` for a bot without levels. */
  readonly defaultDifficulty: Difficulty | null;
  /**
   * How the bot talks about its plays (BG-69): `comment` says why in a line, `analysis`
   * says its own numbers, `none` says nothing. The server sets it, so that no page needs
   * to know a bot by its id.
   */
  readonly commentary: BotCommentary;
  readonly rating: BotRating | null;
}

/** The catalogue: the bots in the server's order, and the run their ratings come from. */
export interface BotCatalogue {
  readonly bots: readonly BotEntry[];
  /** `null` when the server could read no report; then every rating is `null` too. */
  readonly run: RatingsRun | null;
}
