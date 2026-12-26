/**
 * When the live region may speak (BG-69, Q008), as pure functions (TY703): which lines
 * are still to announce, and how long to wait before the region speaks again, so that a
 * fast bot cannot flood a screen reader.
 *
 * @packageDocumentation
 */

import type { CommentaryLine } from "../match";

/** The least time between two announcements, in milliseconds. */
export const ANNOUNCEMENT_GAP_MS = 4000;

/**
 * The newest `seq` among the lines.
 *
 * @param lines - Lines in `seq` order.
 * @returns Their last `seq`; 0 for none.
 */
export function newestSeq(lines: readonly CommentaryLine[]): number {
  return lines.at(-1)?.seq ?? 0;
}

/**
 * The lines the region has not spoken: those after the `seq` it has spoken through.
 *
 * @param lines - Lines in `seq` order.
 * @param spokenThrough - The newest `seq` already spoken, or present when the page opened.
 * @returns The lines to announce, oldest first.
 */
export function pendingLines(
  lines: readonly CommentaryLine[],
  spokenThrough: number,
): readonly CommentaryLine[] {
  return lines.filter((line) => line.seq > spokenThrough);
}

/**
 * How long to wait before the region speaks.
 *
 * @param lastSpokenAt - When it last spoke, in milliseconds on a monotonic clock, or
 *   `null` if it has not spoken.
 * @param now - The clock now.
 * @param gapMs - The least time between two announcements.
 * @returns 0 when it may speak now; otherwise what is left of the gap.
 */
export function waitBefore(
  lastSpokenAt: number | null,
  now: number,
  gapMs: number = ANNOUNCEMENT_GAP_MS,
): number {
  return lastSpokenAt === null ? 0 : Math.max(0, lastSpokenAt + gapMs - now);
}
