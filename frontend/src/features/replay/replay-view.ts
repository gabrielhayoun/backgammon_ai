/**
 * What the replay viewer shows of a frame (BG-45), as pure functions (TY703, TY713): the
 * board's view, the position for the pip counts, the marks that make a turn and a game
 * for stepping, and the sentence the live region says. Nothing here works out a
 * position: a frame's state is drawn as the server sent it (ADR-003).
 *
 * @packageDocumentation
 */

import type { BoardPosition, BoardView } from "../../domain/board";
import type { FrameMarks } from "../../domain/replay";
import { ApiError, describeApiError } from "../../shared/api";
import { OPENING_VIEW } from "../../shared/board";
import { boardViewOf, type MatchEvent, type ReplayFrame } from "../../shared/match";
import { describeEvent } from "../../shared/match-ui";

/**
 * Says where an event stands in a turn and in a game, for the steps by turn and by game
 * (spec Q004): a game starts with `game_started`, and a turn is over at `play_made` or
 * `turn_passed`.
 *
 * @param event - An event of the log.
 * @returns Its marks.
 */
export function marksOf(event: MatchEvent): FrameMarks {
  return {
    startsGame: event.type === "game_started",
    endsTurn: event.type === "play_made" || event.type === "turn_passed",
  };
}

/**
 * The board's view of a frame: the game's position, dice and cube; the opening set-up
 * where the match has no game yet (before the first one, and while a game waits for its
 * opening roll, spec Q009).
 *
 * @param frame - A frame of the replay.
 * @returns What the board draws.
 */
export function boardViewOfFrame(frame: ReplayFrame): BoardView {
  const { game } = frame.state;
  return game === null ? OPENING_VIEW : boardViewOf(game);
}

/**
 * The position of a frame, for the pip counts of the player cards.
 *
 * @param frame - A frame of the replay.
 * @returns The game's position, or the opening one where there is no game.
 */
export function positionOfFrame(frame: ReplayFrame): BoardPosition {
  return boardViewOfFrame(frame).position;
}

/**
 * The line the live region says, and the slider's value text: the event's place in the
 * log and what it did.
 *
 * @param frame - The frame shown.
 * @param count - How many frames the replay has.
 * @returns Such as `Event 12 of 23: White played 13/7 8/7.`
 */
export function announcement(frame: ReplayFrame, count: number): string {
  return `Event ${String(frame.seq)} of ${String(count)}: ${describeEvent(frame.event)}`;
}

/** Why a replay could not be shown, and whether trying again may help. */
export interface ReplayErrorText {
  readonly text: string;
  readonly retry: boolean;
}

/**
 * Explains why a replay could not load. A refusal will not change by itself, so only a
 * failure of the network or the server offers "Try again".
 *
 * @param error - What the replay's query failed with.
 * @returns The sentence for the page, and whether to offer a retry.
 */
export function describeReplayError(error: unknown): ReplayErrorText {
  if (!(error instanceof ApiError)) {
    return {
      text: "The page ran into a problem while opening the replay.",
      retry: true,
    };
  }
  const { failure } = error;
  if (failure.kind === "refused" && failure.code === "FORBIDDEN") {
    return {
      text: "This match was not played in this browser. A replay opens only for the guest who played the match.",
      retry: false,
    };
  }
  if (failure.kind === "refused" && failure.code === "NOT_FOUND") {
    return {
      text: "No such match. It may have been removed, or the server restarted.",
      retry: false,
    };
  }
  return { text: describeApiError(error), retry: true };
}

/**
 * Where to scroll a list so that an item is in view, by the least distance: the list
 * moves only when the item is cut off. The list's own scroll, never the page's, so
 * stepping through a replay does not move the page (and nothing animates, spec Q005).
 *
 * @param itemTop - The item's top, from the top of the list's content.
 * @param itemHeight - The item's height.
 * @param viewTop - The list's current scroll offset.
 * @param viewHeight - The list's visible height.
 * @returns The scroll offset to set.
 */
export function scrollOffset(
  itemTop: number,
  itemHeight: number,
  viewTop: number,
  viewHeight: number,
): number {
  if (itemTop < viewTop) {
    return itemTop;
  }
  const itemBottom = itemTop + itemHeight;
  return itemBottom > viewTop + viewHeight ? itemBottom - viewHeight : viewTop;
}
