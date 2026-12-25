import type { ErrorCode } from "./generated/types.gen";

/**
 * Says what an error code of the wire means, for the player. REST and the match socket
 * share the codes (BG-23, BG-24); the server's own `message` is for logs and
 * developers.
 *
 * @param code - A code of the contract's closed set.
 * @returns One sentence, starting with a capital and ending with a full stop.
 */
export function describeErrorCode(code: ErrorCode): string {
  switch (code) {
    case "INVALID_MESSAGE":
      return "The server could not read a message from this page.";
    case "UNSUPPORTED_PROTOCOL_VERSION":
      return "This page is out of date: reload it.";
    case "STALE_TURN":
      return "That came too late: the game had already moved on.";
    case "WRONG_PHASE":
      return "That is not possible at this point of the game.";
    case "WRONG_SIDE":
      return "It is not your turn.";
    case "UNKNOWN_PLAY":
      return "That is not one of the legal plays of this roll.";
    case "CUBE_UNAVAILABLE":
      return "The cube cannot be turned now.";
    case "NOT_AUTHENTICATED":
      return "Your session has expired.";
    case "FORBIDDEN":
      return "You are not allowed to do that.";
    case "NOT_FOUND":
      return "Not found: it may have been removed, or the server restarted.";
    case "LIMIT_REACHED":
      return "Too many requests, or too many matches in progress: finish or resign one of your matches, or wait a moment, then try again.";
    case "BOT_UNAVAILABLE":
      return "That opponent is not available any more: the list has been updated, choose another one.";
    case "INTERNAL_ERROR":
      return "The server ran into a problem. Try again.";
  }
}
