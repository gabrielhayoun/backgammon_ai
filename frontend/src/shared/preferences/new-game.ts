import { z } from "zod";

import type { Difficulty } from "../match/bot-types";

/** Who the guest played last: two players on one device, or a bot of the catalogue. */
export type OpponentPreference =
  { readonly kind: "hot_seat" } | { readonly kind: "bot"; readonly id: string };

/** How the last game was scored: a match to points, or money. */
export type ScoringPreference = "match" | "money";

/**
 * What the new-game page remembers (BG-68): the last opponent, difficulty and format. The
 * page restores it and checks it against the catalogue, which may no longer list the bot.
 */
export interface NewGamePreferences {
  /** `null` when the guest has not played yet: the page chooses the first available bot. */
  readonly opponent: OpponentPreference | null;
  /** The level last chosen for a bot that has levels, or `null`. */
  readonly difficulty: Difficulty | null;
  readonly format: ScoringPreference;
  /** The points of a match, from 1 to 64. */
  readonly length: number;
  /** Whether a money game plays the Jacoby rule. */
  readonly jacoby: boolean;
}

/** A 5-point match, against the first available bot, without the Jacoby rule. */
export const DEFAULT_NEW_GAME: NewGamePreferences = Object.freeze({
  opponent: null,
  difficulty: null,
  format: "match",
  length: 5,
  jacoby: false,
});

// The stored text is untrusted (TY405): each part is read on its own, so a bad part falls
// back alone and the others stay.
const STORED_NEW_GAME = z.object({
  opponent: z.unknown().optional(),
  difficulty: z.unknown().optional(),
  format: z.unknown().optional(),
  length: z.unknown().optional(),
  jacoby: z.unknown().optional(),
});
const STORED_OPPONENT = z
  .discriminatedUnion("kind", [
    z.object({ kind: z.literal("hot_seat") }),
    z.object({ kind: z.literal("bot"), id: z.string().min(1).max(64) }),
  ])
  .nullable();
const STORED_DIFFICULTY = z.enum(["easy", "medium", "hard"]).nullable();
const STORED_FORMAT = z.enum(["match", "money"]);
const STORED_LENGTH = z.number().int().min(1).max(64);
const STORED_JACOBY = z.boolean();

/**
 * Reads the stored new-game choice.
 *
 * @param value - The parsed JSON of the `newGame` field, or anything else.
 * @returns The choice; each part that is missing or not valid is the default's.
 */
export function parseNewGame(value: unknown): NewGamePreferences {
  const envelope = STORED_NEW_GAME.safeParse(value);
  if (!envelope.success) {
    return DEFAULT_NEW_GAME;
  }
  const opponent = STORED_OPPONENT.safeParse(envelope.data.opponent);
  const difficulty = STORED_DIFFICULTY.safeParse(envelope.data.difficulty);
  const format = STORED_FORMAT.safeParse(envelope.data.format);
  const length = STORED_LENGTH.safeParse(envelope.data.length);
  const jacoby = STORED_JACOBY.safeParse(envelope.data.jacoby);
  return {
    opponent: opponent.success ? opponent.data : DEFAULT_NEW_GAME.opponent,
    difficulty: difficulty.success ? difficulty.data : DEFAULT_NEW_GAME.difficulty,
    format: format.success ? format.data : DEFAULT_NEW_GAME.format,
    length: length.success ? length.data : DEFAULT_NEW_GAME.length,
    jacoby: jacoby.success ? jacoby.data : DEFAULT_NEW_GAME.jacoby,
  };
}
