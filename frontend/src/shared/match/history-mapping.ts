/**
 * Mappers from the history and replay bodies (BG-44) to domain values (BG-45, ADR-006,
 * TY107): camel-case names, branded ids, and the match's own types for events and states.
 * They take values the generated Zod schemas have already parsed, and check what the
 * schemas cannot: a match in progress has no winner and no end time, a finished one has
 * both, and a replay page's frames are numbered without a gap from the `seq` asked. A
 * failure is a {@link WireMappingError} naming the faulty field.
 *
 * @packageDocumentation
 */

import { toMatchId } from "../api/wire-ids";
import type {
  MatchHistory as WireMatchHistory,
  MatchReplay as WireMatchReplay,
  MatchSummary as WireMatchSummary,
  PositionAnalysis as WirePositionAnalysis,
  ReplayFrame as WireReplayFrame,
} from "../api/generated/types.gen";
import {
  toEventCommentary,
  toMatchEvent,
  toMatchState,
  toSettings,
  toUser,
  within,
  WireMappingError,
} from "./match-mapping";
import type {
  HistoryPage,
  MatchFormat,
  MatchSummary,
  PositionAnalysis,
  ReplayFrame,
  ReplayPage,
  Seats,
} from "./match-types";

function toSeats(seats: WireMatchSummary["seats"]): Seats {
  return { white: toUser(seats.white), black: toUser(seats.black) };
}

/**
 * Maps a match's format.
 *
 * @param format - A `MatchFormat` from the wire.
 * @returns The length, or the Jacoby rule of a money session.
 */
export function toFormat(format: WireMatchSummary["format"]): MatchFormat {
  return format.type === "match"
    ? { length: format.length, jacoby: false }
    : { length: null, jacoby: format.jacoby };
}

/**
 * Maps one line of the history.
 *
 * @param summary - A `MatchSummary` from the wire.
 * @returns The line, with a branded id.
 * @throws WireMappingError when a match in progress has a winner or an end time, or a
 *   finished one lacks either.
 */
export function toMatchSummary(summary: WireMatchSummary): MatchSummary {
  const finished = summary.status === "finished";
  if (finished !== (summary.winner !== null)) {
    throw new WireMappingError(
      "winner",
      finished ? "a finished match has a winner" : "a match in progress has no winner",
    );
  }
  if (finished !== (summary.finished_at !== null)) {
    throw new WireMappingError(
      "finished_at",
      finished
        ? "a finished match has an end time"
        : "a match in progress has no end time",
    );
  }
  return {
    matchId: toMatchId(summary.match_id),
    seats: toSeats(summary.seats),
    opponent: summary.opponent === null ? null : toUser(summary.opponent),
    format: toFormat(summary.format),
    score: { white: summary.score.white, black: summary.score.black },
    status: summary.status,
    winner: summary.winner,
    result: summary.result,
    startedAt: summary.started_at,
    finishedAt: summary.finished_at,
  };
}

/**
 * Maps a page of the history.
 *
 * @param history - A `MatchHistory` from the wire.
 * @returns The page, newest first.
 * @throws WireMappingError naming the faulty line, as `matches[1].winner`.
 */
export function toHistoryPage(history: WireMatchHistory): HistoryPage {
  return {
    matches: history.matches.map((summary, index) =>
      within(`matches[${String(index)}]`, () => toMatchSummary(summary)),
    ),
    nextCursor: history.next_cursor,
  };
}

function toAnalysis(analysis: WirePositionAnalysis): PositionAnalysis {
  // The wire's chances are the domain's, side by side (the schema bounds them).
  return { white: { ...analysis.white }, black: { ...analysis.black } };
}

/**
 * Maps one frame of a replay.
 *
 * @param frame - A `ReplayFrame` from the wire.
 * @returns The frame: its `seq`, its event, the match after it, the network's analysis
 *   of its position (BG-64), or `null` when it has none, and what a bot said with the
 *   event (BG-66).
 * @throws WireMappingError when the match's board or cube is not a valid value, or a
 *   line of commentary is not the frame's own.
 */
export function toReplayFrame(frame: WireReplayFrame): ReplayFrame {
  return {
    seq: frame.seq,
    event: within("event", () => toMatchEvent(frame.event)),
    state: within("state", () => toMatchState(frame.state)),
    analysis: frame.analysis === null ? null : toAnalysis(frame.analysis),
    commentary: toEventCommentary(frame.commentary, frame.seq),
  };
}

/**
 * Maps a page of a replay, and checks that its frames are numbered as a viewer assumes:
 * the first is `after + 1`, each the one after the last, and `next_after`, when there is
 * one, is the last frame's `seq` (so asking for it always makes progress).
 *
 * @param page - A `MatchReplay` from the wire.
 * @param after - The `after` the page was asked with.
 * @returns The page.
 * @throws WireMappingError naming the faulty field, as `frames[3].seq`.
 */
export function toReplayPage(page: WireMatchReplay, after: number): ReplayPage {
  const frames = page.frames.map((frame, index) => {
    if (frame.seq !== after + index + 1) {
      throw new WireMappingError(
        `frames[${String(index)}].seq`,
        `expected ${String(after + index + 1)}, got ${String(frame.seq)}`,
      );
    }
    return within(`frames[${String(index)}]`, () => toReplayFrame(frame));
  });
  const last = frames.at(-1);
  if (page.next_after !== null && page.next_after !== last?.seq) {
    throw new WireMappingError("next_after", "it names the last frame of the page");
  }
  return {
    matchId: toMatchId(page.match_id),
    seats: toSeats(page.seats),
    settings: toSettings(page.settings),
    status: page.status,
    version: page.version,
    frames,
    nextAfter: page.next_after,
  };
}
