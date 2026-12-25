import { ApiError, describeApiError, isMatchId, type MatchId } from "../shared/api";

/** An address under `/matches/` whose id cannot be a match's. */
export class InvalidMatchIdError extends Error {
  constructor(value: string) {
    super(`Not a match id: ${JSON.stringify(value)}.`);
    this.name = "InvalidMatchIdError";
  }
}

/**
 * Reads the match id of a game room's address (the route's `params.parse`).
 *
 * @param value - The `$matchId` part of the path, decoded.
 * @returns The branded id.
 * @throws InvalidMatchIdError when it is not an `Identifier` of the contract, so the
 *   room's error page says "No such match" without a request.
 */
export function parseMatchIdParam(value: string): MatchId {
  if (!isMatchId(value)) {
    throw new InvalidMatchIdError(value);
  }
  return value;
}

/** What a game room that could not open says. */
export interface RoomErrorText {
  readonly title: string;
  readonly text: string;
  /** Whether trying again may help. */
  readonly retry: boolean;
}

/**
 * Explains why a game room could not open.
 *
 * @param error - What the route's loader or parameters threw.
 * @returns A title, a sentence, and whether to offer "Try again".
 */
export function describeRoomError(error: unknown): RoomErrorText {
  // The router wraps what `params.parse` throws in its own error, as the cause.
  const invalidId =
    error instanceof InvalidMatchIdError ||
    (error instanceof Error && error.cause instanceof InvalidMatchIdError);
  if (invalidId) {
    return {
      title: "No such match",
      text: "This address does not name a match.",
      retry: false,
    };
  }
  if (!(error instanceof ApiError)) {
    return {
      title: "Something went wrong",
      text: "The page ran into a problem while opening the match.",
      retry: true,
    };
  }
  const { failure } = error;
  if (failure.kind === "refused" && failure.code === "NOT_FOUND") {
    return {
      title: "No such match",
      text: "It may have ended, or the server restarted.",
      retry: false,
    };
  }
  if (failure.kind === "refused" && failure.code === "FORBIDDEN") {
    return {
      title: "Not your match",
      text: "Only the match's players can open its room.",
      retry: false,
    };
  }
  return {
    title: "The match could not be loaded",
    text: describeApiError(error),
    retry: true,
  };
}

/**
 * Explains why a watch view could not open. A match that is not an exhibition is refused
 * with `FORBIDDEN`: the view says so plainly, and why; every other failure reads as the
 * game room's.
 *
 * @param error - What the route's loader or parameters threw.
 * @returns A title, a sentence, and whether to offer "Try again".
 */
export function describeWatchError(error: unknown): RoomErrorText {
  if (
    error instanceof ApiError &&
    error.failure.kind === "refused" &&
    error.failure.code === "FORBIDDEN"
  ) {
    return {
      title: "This match cannot be watched",
      text: "Only matches between two bots, started from the arena, can be watched. A game that someone plays is private to its players.",
      retry: false,
    };
  }
  return describeRoomError(error);
}
