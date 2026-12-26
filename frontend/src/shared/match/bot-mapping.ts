/**
 * Maps the bot catalogue from the wire (BG-68). The generated schema checks the shapes;
 * the mapper checks what it cannot: the ids are distinct, the rungs strictly increase (the
 * list is in the server's order), and a bot offers levels exactly when it has a default one
 * that is among them. A failure is a {@link WireMappingError}, so the page shows its error
 * state rather than a wrong list.
 *
 * @packageDocumentation
 */

import { toUserId } from "../api/wire-ids";
import type {
  BotCatalogue as WireCatalogue,
  BotRating as WireRating,
  CatalogueBot as WireBot,
  RatingsRun as WireRun,
} from "../api/generated/types.gen";
import type { BotCatalogue, BotEntry, BotRating, RatingsRun } from "./bot-types";
import { WireMappingError } from "./match-mapping";

function toRating(rating: WireRating): BotRating {
  const record = rating.vs_pubeval;
  return {
    fibs: rating.fibs_rating,
    played: rating.matches_played,
    won: rating.matches_won,
    vsPubEval:
      record === null
        ? null
        : {
            games: record.games,
            pointsPerGame: record.points_per_game,
            low: record.low,
            high: record.high,
          },
  };
}

function toRun(run: WireRun): RatingsRun {
  return {
    asOf: run.as_of,
    matchLength: run.match_length,
    matches: run.matches,
    matchesPerPair: run.matches_per_pair,
    cube: run.cube,
  };
}

function toEntry(bot: WireBot, index: number): BotEntry {
  const path = `bots[${String(index)}]`;
  const { difficulties, default_difficulty: fallback } = bot;
  const consistent =
    fallback === null ? difficulties.length === 0 : difficulties.includes(fallback);
  if (!consistent) {
    throw new WireMappingError(
      `${path}.default_difficulty`,
      "a bot has a default level exactly when it offers levels, and offers it",
    );
  }
  return {
    id: toUserId(bot.id),
    name: bot.display_name,
    summary: bot.summary,
    rung: bot.rung,
    available: bot.available,
    difficulties,
    defaultDifficulty: fallback,
    commentary: bot.commentary,
    rating: bot.rating === null ? null : toRating(bot.rating),
  };
}

/**
 * Maps the catalogue `GET /api/v1/bots` answers.
 *
 * @param catalogue - The parsed wire value.
 * @returns The bots in the server's order, with the ratings' run.
 * @throws WireMappingError for a list that repeats an id, is out of rung order, or has a
 *   bot whose levels and default level disagree.
 */
export function toBotCatalogue(catalogue: WireCatalogue): BotCatalogue {
  const seen = new Set<string>();
  let previousRung = 0;
  const bots = catalogue.bots.map((bot, index) => {
    const entry = toEntry(bot, index);
    if (seen.has(entry.id)) {
      throw new WireMappingError(`bots[${String(index)}].id`, "the id is listed twice");
    }
    seen.add(entry.id);
    if (entry.rung <= previousRung) {
      throw new WireMappingError(
        `bots[${String(index)}].rung`,
        "the bots are not in the order of their rungs",
      );
    }
    previousRung = entry.rung;
    return entry;
  });
  return {
    bots,
    run: catalogue.ratings_run === null ? null : toRun(catalogue.ratings_run),
  };
}
