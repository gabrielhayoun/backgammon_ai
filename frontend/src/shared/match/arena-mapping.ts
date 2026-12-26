/**
 * Mappers from the arena's bodies (BG-67) to domain values (BG-71, ADR-006, TY107): the
 * list of exhibitions and the one a start answers with. They take values the generated
 * Zod schemas have already parsed, and check what the schemas cannot: an exhibition in
 * progress has no winner and no end time, and a finished one has both. A failure is a
 * {@link WireMappingError} naming the faulty field.
 *
 * @packageDocumentation
 */

import { toMatchId } from "../api/wire-ids";
import type {
  ExhibitionSummary as WireExhibition,
  Exhibitions as WireExhibitions,
} from "../api/generated/types.gen";
import { toFormat } from "./history-mapping";
import { toUser, WireMappingError } from "./match-mapping";
import type { Exhibition } from "./match-types";

/**
 * Maps one exhibition.
 *
 * @param summary - An `ExhibitionSummary` from the wire.
 * @returns The exhibition, with a branded id.
 * @throws WireMappingError when an exhibition in progress has a winner or an end time, or
 *   a finished one lacks either.
 */
export function toExhibition(summary: WireExhibition): Exhibition {
  const finished = summary.status === "finished";
  if (finished !== (summary.winner !== null)) {
    throw new WireMappingError(
      "winner",
      finished
        ? "a finished exhibition has a winner"
        : "an exhibition in progress has no winner",
    );
  }
  if (finished !== (summary.finished_at !== null)) {
    throw new WireMappingError(
      "finished_at",
      finished
        ? "a finished exhibition has an end time"
        : "an exhibition in progress has no end time",
    );
  }
  return {
    matchId: toMatchId(summary.match_id),
    seats: { white: toUser(summary.white), black: toUser(summary.black) },
    difficulties: {
      white: summary.white_difficulty,
      black: summary.black_difficulty,
    },
    format: toFormat(summary.format),
    score: { white: summary.score.white, black: summary.score.black },
    status: summary.status,
    winner: summary.winner,
    paid: summary.paid,
    startedAt: summary.started_at,
    finishedAt: summary.finished_at,
  };
}

/**
 * Maps the list of exhibitions, newest first as the server sends it.
 *
 * @param list - An `Exhibitions` body from the wire.
 * @returns The exhibitions, in the server's order.
 * @throws WireMappingError naming the exhibition's field (`matches.2.winner`).
 */
export function toExhibitions(list: WireExhibitions): readonly Exhibition[] {
  return list.matches.map((summary, index) => {
    try {
      return toExhibition(summary);
    } catch (error) {
      if (error instanceof WireMappingError) {
        throw new WireMappingError(
          `matches.${String(index)}.${error.path}`,
          error.detail,
        );
      }
      throw error;
    }
  });
}
