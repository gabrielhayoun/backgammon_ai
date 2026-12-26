/**
 * The words of the commentary panel (BG-69), as pure functions: what a line is called,
 * who said it, what the panel says about a bot that does not comment, and what the live
 * region says about new lines. A line's own text is the server's and is never built into
 * a sentence of markup: it is a plain string for a text node (TZ103).
 *
 * @packageDocumentation
 */

import type { Side } from "../../domain/board";
import type {
  CommentaryKind,
  CommentaryLine,
  CommentarySpeaker,
  Seats,
} from "../match";
import { SIDE_NAMES } from "./match-text";

/** What each kind of line is called, as a label. */
export const KIND_NAMES: Readonly<Record<CommentaryKind, string>> = Object.freeze({
  comment: "Comment",
  analysis: "Analysis",
  notice: "Notice",
});

/**
 * Who said a line: the bot's name at the seat, and the seat's colour, which tells apart
 * one bot that holds both seats.
 *
 * @param seats - Who plays each side.
 * @param side - The line's side.
 * @returns Such as `Claude Opus 5.5 (Black)`.
 */
export function authorText(seats: Seats, side: Side): string {
  return `${seats[side].displayName} (${SIDE_NAMES[side]})`;
}

function joinNames(names: readonly string[]): string {
  const [first, second] = names;
  return names.length === 2 && first !== undefined && second !== undefined
    ? `${first} and ${second}`
    : names.join(", ");
}

function namesWhere(
  speakers: readonly CommentarySpeaker[],
  talk: CommentarySpeaker["talk"],
): readonly string[] {
  return [
    ...new Set(speakers.filter((speaker) => speaker.talk === talk).map((s) => s.name)),
  ];
}

/**
 * What the panel says about the bots that say nothing.
 *
 * @param speakers - The seats held by bots, and how each talks.
 * @returns Such as `Random does not comment on its plays.`; `null` when every bot talks
 *   or is not known.
 */
export function silentNote(speakers: readonly CommentarySpeaker[]): string | null {
  const names = namesWhere(speakers, "none");
  if (names.length === 0) {
    return null;
  }
  return names.length === 1
    ? `${joinNames(names)} does not comment on its plays.`
    : `${joinNames(names)} do not comment on their plays.`;
}

/**
 * What the panel says before any line has come.
 *
 * @param speakers - The seats held by bots, and how each talks.
 * @returns `null` when every bot is silent (the note says it all); otherwise that
 *   nothing has been said, with what to expect from the bots that talk.
 */
export function emptyText(speakers: readonly CommentarySpeaker[]): string | null {
  if (speakers.length > 0 && speakers.every((speaker) => speaker.talk === "none")) {
    return null;
  }
  const comments = namesWhere(speakers, "comment");
  const analyses = namesWhere(speakers, "analysis");
  const expects = [
    ...(comments.length === 0
      ? []
      : [`${joinNames(comments)} comments after each play.`]),
    ...(analyses.length === 0
      ? []
      : [`${joinNames(analyses)} says its chances after each play.`]),
  ];
  return ["Nothing has been said yet.", ...expects].join(" ");
}

/**
 * The sentence for a notice in the connection area: where the seat is, then the server's
 * own words, which name the bot and who plays now.
 *
 * @param line - A notice.
 * @returns Such as `Black: Claude Opus 5.5 is resting: …`.
 */
export function noticeText(line: CommentaryLine): string {
  return `${SIDE_NAMES[line.side]}: ${line.text}`;
}

/**
 * What the live region says of the lines that are new.
 *
 * @param lines - The new lines, oldest first; at least one.
 * @param seats - Who plays each side.
 * @returns For one line, `Claude Opus 5.5, comment: Hitting loose is worth it.`; for
 *   several, their count and the latest of them.
 */
export function announcementText(
  lines: readonly CommentaryLine[],
  seats: Seats,
): string {
  const latest = lines.at(-1);
  if (latest === undefined) {
    return "";
  }
  const one = `${seats[latest.side].displayName}, ${latest.kind}: ${latest.text}`;
  return lines.length === 1 ? one : `${String(lines.length)} new lines. Latest, ${one}`;
}
