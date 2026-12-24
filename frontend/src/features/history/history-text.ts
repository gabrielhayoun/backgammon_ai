/**
 * The words of the history page (BG-45): a match's label, its outcome from the guest's
 * side, its date, as pure functions of a history line (TY703, TY713). They describe what
 * the server sent: the outcome comes from the line's `result`, `winner` and `score`,
 * never from the rules.
 *
 * @packageDocumentation
 */

import type { Side } from "../../domain/board";
import type { MatchSummary } from "../../shared/match";
import { formatName, SIDE_NAMES } from "../../shared/match-ui";

/**
 * Names a match: how it is scored and who it was played against.
 *
 * @param summary - A history line.
 * @returns Such as `5-point match against Random`, or `3-point match in hot-seat`.
 */
export function matchLabel(summary: MatchSummary): string {
  const format = formatName(summary.format);
  return summary.opponent === null
    ? `${format} in hot-seat`
    : `${format} against ${summary.opponent.displayName}`;
}

/** The side the guest played, or `null` in hot-seat, where it played both. */
function guestSide(summary: MatchSummary): Side | null {
  if (summary.opponent === null) {
    return null;
  }
  return summary.opponent.id === summary.seats.white.id ? "black" : "white";
}

function opposite(side: Side): Side {
  return side === "white" ? "black" : "white";
}

/**
 * Says how a match stands or ended, from the guest's side: `Won 5 to 2`, `Lost 0 to 5`,
 * `In progress, 2 to 1`; in hot-seat, where the guest played both sides, the side that
 * won (`Black won 3 to 1`) and, while it is played, both scores (`In progress, White 1,
 * Black 0`).
 *
 * @param summary - A history line.
 * @returns One short sentence.
 */
export function outcomeLine(summary: MatchSummary): string {
  const { score, winner } = summary;
  const mine = guestSide(summary);
  if (winner !== null) {
    const pair = (side: Side) =>
      `${String(score[side])} to ${String(score[opposite(side)])}`;
    if (mine !== null) {
      return `${summary.result === "won" ? "Won" : "Lost"} ${pair(mine)}`;
    }
    return `${SIDE_NAMES[winner]} won ${pair(winner)}`;
  }
  return mine === null
    ? `In progress, White ${String(score.white)}, Black ${String(score.black)}`
    : `In progress, ${String(score[mine])} to ${String(score[opposite(mine)])}`;
}

/**
 * Writes when a match started, in English and in the given time zone.
 *
 * @param iso - The start time (ISO 8601 with an offset).
 * @param timeZone - An IANA time zone name; the browser's own when left out.
 * @returns Such as `24 Dec 2026, 12:00`.
 */
export function formatStarted(iso: string, timeZone?: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    dateStyle: "medium",
    timeStyle: "short",
    ...(timeZone === undefined ? {} : { timeZone }),
  }).format(new Date(iso));
}

/**
 * The accessible name of a row's replay link, which tells the rows apart.
 *
 * @param summary - A history line.
 * @param timeZone - The time zone to write the date in; the browser's when left out.
 * @returns Such as `Replay the 5-point match against Random from 24 Dec 2026, 12:00`.
 */
export function replayLinkLabel(summary: MatchSummary, timeZone?: string): string {
  return `Replay the ${matchLabel(summary)} from ${formatStarted(summary.startedAt, timeZone)}`;
}

/**
 * The accessible name of a row's game-room link.
 *
 * @param summary - A history line.
 * @param timeZone - The time zone to write the date in; the browser's when left out.
 * @returns Such as `Open the game room of the 3-point match in hot-seat from 24 Dec 2026, 14:05`.
 */
export function roomLinkLabel(summary: MatchSummary, timeZone?: string): string {
  return `Open the game room of the ${matchLabel(summary)} from ${formatStarted(summary.startedAt, timeZone)}`;
}
