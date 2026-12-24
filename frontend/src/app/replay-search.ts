import { z } from "zod";

/** The replay route's search (BG-45, spec Q002): the event shown, as the log numbers it. */
export interface ReplaySearch {
  /** The `seq` of the event shown, from 1; `undefined` for the first. */
  readonly frame?: number | undefined;
}

const zFrame = z.int().min(1);

/**
 * Reads the replay route's search (the route's `validateSearch`, TY405): the router has
 * already read the query string as JSON, so `?frame=12` arrives as the number 12. What is
 * not a whole number from 1 becomes `undefined` and the viewer opens at the first event;
 * one past the last event is the viewer's to clamp, as it knows the length. The key is
 * always present: the router merges this result over the raw search it parsed (the
 * root's), so a key left out would let `?frame=twelve` through as it came.
 *
 * @param search - The search the router parsed.
 * @returns The `frame`, when it is valid.
 */
export function parseReplaySearch(search: Record<string, unknown>): ReplaySearch {
  const frame = zFrame.safeParse(search.frame);
  return { frame: frame.success ? frame.data : undefined };
}
