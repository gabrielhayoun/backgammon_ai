/**
 * The words of the arena (BG-71): the names on a list line, how an exhibition stands, the
 * sentences of the refusals and of the watch view's connection. Pure functions of what the
 * server sent (TY703, TY713); none of them decides what is legal (ADR-003).
 *
 * @packageDocumentation
 */

import type { Side } from "../../domain/board";
import { type ApiError, describeApiError, toApiError } from "../../shared/api";
import type { Difficulty, Exhibition, User } from "../../shared/match";
import { difficultyName } from "../../shared/match-setup";
import { formatName, SIDE_NAMES } from "../../shared/match-ui";
import type { ConnectionStatus } from "../../shared/ws";

/**
 * Names a seat: the bot, and its level when it plays at one.
 *
 * @param user - The bot.
 * @param difficulty - The level it plays at, or `null`.
 * @returns Such as `Claude Opus 5.5 (Hard)` or `TD 0-ply`.
 */
export function seatLabel(user: User, difficulty: Difficulty | null): string {
  return difficulty === null
    ? user.displayName
    : `${user.displayName} (${difficultyName(difficulty)})`;
}

/**
 * Names an exhibition on the list.
 *
 * @param exhibition - A list line.
 * @returns Such as `3-point match: Claude Opus 5.5 (Hard) as White against TD 1-ply as
 *   Black`.
 */
export function exhibitionLabel(exhibition: Exhibition): string {
  const { seats, difficulties } = exhibition;
  return `${formatName(exhibition.format)}: ${seatLabel(seats.white, difficulties.white)} as White against ${seatLabel(seats.black, difficulties.black)} as Black`;
}

/**
 * Says how an exhibition stands or ended.
 *
 * @param exhibition - A list line.
 * @returns Such as `Score: White 1, Black 0` while it is played, or `Won by White, 3 to
 *   1` once it ended.
 */
export function exhibitionStanding(exhibition: Exhibition): string {
  const { score, winner } = exhibition;
  if (winner === null) {
    return `Score: White ${String(score.white)}, Black ${String(score.black)}`;
  }
  const loser: Side = winner === "white" ? "black" : "white";
  return `Won by ${SIDE_NAMES[winner]}, ${String(score[winner])} to ${String(score[loser])}`;
}

/** Said beside an exhibition in which a paid model plays. */
export const PAID_NOTE =
  "A paid model plays: its calls count against the daily budget.";

/**
 * Writes when an exhibition started, in English and in the given time zone.
 *
 * @param iso - The start time (ISO 8601 with an offset).
 * @param timeZone - An IANA time zone name; the browser's own when left out.
 * @returns Such as `25 Dec 2026, 12:00`.
 */
export function formatStarted(iso: string, timeZone?: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    dateStyle: "medium",
    timeStyle: "short",
    ...(timeZone === undefined ? {} : { timeZone }),
  }).format(new Date(iso));
}

/**
 * The accessible name of a line's link, which tells the lines apart.
 *
 * @param verb - `Watch` or `Replay`.
 * @param exhibition - A list line.
 * @param timeZone - The time zone to write the date in; the browser's when left out.
 * @returns Such as `Watch the 3-point match: Random as White against TD 0-ply as Black,
 *   started 25 Dec 2026, 12:00`.
 */
export function linkLabel(
  verb: "Watch" | "Replay",
  exhibition: Exhibition,
  timeZone?: string,
): string {
  return `${verb} the ${exhibitionLabel(exhibition)}, started ${formatStarted(exhibition.startedAt, timeZone)}`;
}

/**
 * Says why an exhibition could not start.
 *
 * @param error - What the start threw.
 * @returns A sentence for the form's alert: the arena's own for the two refusals the
 *   server makes (`LIMIT_REACHED`, `BOT_UNAVAILABLE`), the page's usual words otherwise.
 */
export function describeStartFailure(error: ApiError): string {
  const { failure } = error;
  if (failure.kind === "refused" && failure.code === "LIMIT_REACHED") {
    return "The arena is full, or a match with a paid model is already running, or you already have a match in it. Wait for one to finish, or watch one from the list.";
  }
  if (failure.kind === "refused" && failure.code === "BOT_UNAVAILABLE") {
    return "One of these bots is not available any more: the list has been updated, choose again.";
  }
  return describeApiError(error);
}

/**
 * Whether a failure is the server saying a bot is gone, so that the list of bots is
 * asked again.
 *
 * @param error - What the start threw.
 * @returns `true` for `BOT_UNAVAILABLE`.
 */
export function isBotUnavailable(error: Error): boolean {
  const { failure } = toApiError(error);
  return failure.kind === "refused" && failure.code === "BOT_UNAVAILABLE";
}

/**
 * Says where a watcher's connection stands.
 *
 * @param status - The connection's status.
 * @returns One or two sentences.
 */
export function watchConnectionText(status: ConnectionStatus): string {
  switch (status.kind) {
    case "idle":
      return "Not connected.";
    case "connecting":
      return status.attempt === 0 ? "Connecting to the match…" : "Reconnecting…";
    case "open":
      return "Connected: you see the match live.";
    case "waiting":
      return `Connection lost. Reconnecting (attempt ${String(status.attempt)})…`;
    case "renewing-session":
      return "Your session expired. Signing you in again…";
    case "closed":
      return "Disconnected.";
    case "refused":
      switch (status.reason) {
        case "forbidden":
          return "This match cannot be watched: only matches between two bots, started from the arena, can.";
        case "not-found":
          return "This match does not exist any more: the server may have restarted.";
        case "limit-reached":
          return "Too many people are watching this match, or from your network. Try again in a minute.";
        case "outdated":
          return "This page is out of date. Reload it to keep watching.";
        case "frame-too-large":
          return "The connection failed because of an error in this page. Reload it to keep watching.";
      }
  }
}
