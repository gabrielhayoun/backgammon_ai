/**
 * The bot catalogue in its wire form (BG-68), for tests: a ladder as the server lists it,
 * with and without the three Claude entries it adds while Claude can be called. Each
 * builder returns a new value, so a test changes the one field it is about.
 */

import type {
  BotCatalogue,
  BotRating,
  CatalogueBot,
  Difficulty,
  RatingsRun,
} from "../shared/api/generated/types.gen";

const LEVELS: readonly Difficulty[] = ["easy", "medium", "hard"];

/** A bot of the ladder: no levels, available, no rating unless the test gives one. */
export function ladderBot(
  id: string,
  rung: number,
  overrides: Partial<CatalogueBot> = {},
): CatalogueBot {
  return {
    id,
    display_name: id
      .replace(/^bot-/, "")
      .replace(/^\w/, (first) => first.toUpperCase()),
    summary: `The summary of ${id}.`,
    rung,
    available: true,
    rating: null,
    difficulties: [],
    default_difficulty: null,
    commentary: "none",
    ...overrides,
  };
}

/** A bot with levels: easy, medium and hard, medium by default. */
export function leveledBot(
  id: string,
  rung: number,
  overrides: Partial<CatalogueBot> = {},
): CatalogueBot {
  return ladderBot(id, rung, {
    difficulties: [...LEVELS],
    default_difficulty: "medium",
    commentary: "comment",
    ...overrides,
  });
}

/** A rating entry, with results against PubEval unless `vsPubEval` is `null`. */
export function rating(
  fibs: number,
  played: number,
  won: number,
  vsPubEval: BotRating["vs_pubeval"] = {
    games: 1000,
    points_per_game: 0.19,
    low: 0.12,
    high: 0.26,
  },
): BotRating {
  return {
    fibs_rating: fibs,
    matches_played: played,
    matches_won: won,
    vs_pubeval: vsPubEval,
  };
}

/** The run of the ratings: 5-point matches with the cube, 100 a pair. */
export const RATINGS_RUN: RatingsRun = {
  as_of: "2026-12-25",
  match_length: 5,
  matches: 1500,
  matches_per_pair: 100,
  cube: true,
};

/** Four rungs, three of them rated, none with levels: what the server lists without Claude. */
export function ladderCatalogue(): BotCatalogue {
  return {
    bots: [
      ladderBot("bot-random", 1, {
        display_name: "Random",
        summary: "Plays a random legal play. Never doubles.",
        rating: rating(1264, 300, 12, {
          games: 1000,
          points_per_game: -0.8,
          low: -0.9,
          high: -0.7,
        }),
      }),
      ladderBot("bot-heuristic", 2, {
        display_name: "Heuristic",
        summary: "Plays by a few rules of thumb.",
        rating: rating(1459, 300, 150),
      }),
      ladderBot("bot-td-0ply", 3, {
        display_name: "TD 0-ply",
        summary: "The TD-Gammon network, looking at the position only.",
        rating: rating(1620, 300, 240),
        commentary: "analysis",
      }),
      ladderBot("bot-td-1ply", 4, {
        display_name: "TD 1-ply",
        summary: "The TD-Gammon network, looking one roll ahead.",
        commentary: "analysis",
      }),
    ],
    ratings_run: { ...RATINGS_RUN },
  };
}

/** The ladder and, after it, Claude's three models, each with levels. */
export function claudeCatalogue(): BotCatalogue {
  const ladder = ladderCatalogue();
  return {
    ...ladder,
    bots: [
      ...ladder.bots,
      leveledBot("bot-claude-haiku-5-5", 5, {
        display_name: "Claude Haiku 5.5",
        summary: "Claude Haiku chooses each play and says why in one line.",
      }),
      leveledBot("bot-claude-sonnet-5-5", 6, {
        display_name: "Claude Sonnet 5.5",
        summary: "Claude Sonnet chooses each play and says why in one line.",
      }),
      leveledBot("bot-claude-opus-5-5", 7, {
        display_name: "Claude Opus 5.5",
        summary: "Claude Opus chooses each play and says why in one line.",
        default_difficulty: "hard",
      }),
    ],
  };
}
