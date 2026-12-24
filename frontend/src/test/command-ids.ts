import type { CommandId } from "../shared/api";
import { createCommandId } from "../shared/ws/command-id";

/** 2026-12-24T12:00:00Z, the time of the golden fixtures' command ids. */
const NOON = Date.UTC(2026, 11, 24, 12);

/**
 * A source of readable, distinct command ids for tests, one millisecond apart:
 * `01a2a7ec-2200-7000-8000-000000000000`, then `01a2a7ec-2201-…`, `01a2a7ec-2202-…`.
 *
 * @returns A function that returns the next id.
 */
export function commandIdSequence(): () => CommandId {
  let next = 0;
  return () => {
    const id = createCommandId(NOON + next, (bytes) => {
      bytes.fill(0);
    });
    next += 1;
    return id;
  };
}
