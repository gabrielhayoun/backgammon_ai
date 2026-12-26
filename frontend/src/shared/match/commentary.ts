/**
 * What the pages derive from the lines a bot said (BG-69), as pure functions (TY703,
 * TY713): the merge that keeps a session's one list in order and without copies, who
 * talks and how (from the seats and the catalogue), the latest notice of each seat, and
 * the lines of one event. Nothing here knows a bot by its id: how a bot talks is the
 * catalogue's field (ADR-003).
 *
 * @packageDocumentation
 */

import { SIDES, type Side } from "../../domain/board";
import type { BotCatalogue, BotCommentary } from "./bot-types";
import type { CommentaryLine, Seats } from "./match-types";

/** How a seat's player talks: the catalogue's word, or `unknown` when it is not listed. */
export type Talk = BotCommentary | "unknown";

/** A seat held by a bot, and how that bot talks. */
export interface CommentarySpeaker {
  readonly side: Side;
  /** The bot's name, as the seat shows it. */
  readonly name: string;
  readonly talk: Talk;
}

/**
 * The identity of a line: an event, a bot and a kind say one line at most (BG-66), so a
 * line that arrives twice, once in a snapshot and once with its event, is one.
 *
 * @param line - A line.
 * @returns Its key.
 */
export function lineKey(line: CommentaryLine): string {
  return `${String(line.seq)}\u0000${line.author}\u0000${line.kind}`;
}

/**
 * Adds lines to a session's list: in `seq` order, in arrival order within a `seq`, and
 * once for each `(seq, author, kind)` (BG-66's note to its clients, spec E003).
 *
 * @param held - The lines held, in order.
 * @param incoming - The lines that arrived.
 * @returns `held` itself when nothing is new, so that a store does not change; otherwise
 *   a new list.
 */
export function mergeCommentary(
  held: readonly CommentaryLine[],
  incoming: readonly CommentaryLine[],
): readonly CommentaryLine[] {
  const seen = new Set(held.map(lineKey));
  const fresh = incoming.filter((line) => {
    const key = lineKey(line);
    if (seen.has(key)) {
      return false;
    }
    seen.add(key);
    return true;
  });
  if (fresh.length === 0) {
    return held;
  }
  // `sort` is stable: lines of one `seq` keep the order they arrived in.
  return [...held, ...fresh].sort((first, second) => first.seq - second.seq);
}

/**
 * The seats held by a bot, with how each talks: what makes a Commentary tab, and what it
 * says about a bot that does not comment.
 *
 * @param seats - Who plays each side.
 * @param bots - The catalogue, or `null` while it is loading or failed.
 * @returns White's seat first; empty when no bot plays (hot-seat).
 */
export function speakersOf(
  seats: Seats,
  bots: BotCatalogue | null,
): readonly CommentarySpeaker[] {
  return SIDES.flatMap((side) => {
    const user = seats[side];
    if (user.kind !== "bot") {
      return [];
    }
    const entry = bots?.bots.find((bot) => bot.id === user.id);
    return [{ side, name: user.displayName, talk: entry?.commentary ?? "unknown" }];
  });
}

/**
 * The latest notice of each seat: a seat that fell back to the heuristic bot says so
 * once per switch, and stays on the fallback until the server says otherwise.
 *
 * @param lines - The lines held, in order.
 * @returns At most one line for each side, White's first.
 */
export function noticesOf(lines: readonly CommentaryLine[]): readonly CommentaryLine[] {
  return SIDES.flatMap((side) => {
    const latest = lines.findLast(
      (line) => line.kind === "notice" && line.side === side,
    );
    return latest === undefined ? [] : [latest];
  });
}

/**
 * The lines said with one event.
 *
 * @param lines - The lines held, or a replay's.
 * @param seq - The event's `seq`.
 * @returns The lines of that event, in order.
 */
export function linesAt(
  lines: readonly CommentaryLine[],
  seq: number,
): readonly CommentaryLine[] {
  return lines.filter((line) => line.seq === seq);
}
