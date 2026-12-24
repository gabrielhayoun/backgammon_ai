/** The delay before the first reconnection, before jitter: half a second. */
export const BASE_RECONNECT_DELAY_MS = 500;

/** The longest wait between two reconnections: 30 seconds. */
export const MAX_RECONNECT_DELAY_MS = 30_000;

/**
 * How long to wait before reconnecting: an exponential backoff (500 ms doubling at each
 * failed attempt, up to 30 s) with "equal jitter": half the delay, plus a random part
 * of the other half. Clients that lost the same server spread their reconnections, and
 * none reconnects at once.
 *
 * @param attempt - How many reconnections have failed in a row, from 0.
 * @param random - A source of numbers from 0 (included) to 1 (excluded), such as
 *   `Math.random`.
 * @returns The delay in milliseconds, from 250 to 30,000.
 * @throws RangeError when `attempt` is not a non-negative integer.
 */
export function reconnectDelay(attempt: number, random: () => number): number {
  if (!Number.isInteger(attempt) || attempt < 0) {
    throw new RangeError(
      `An attempt is a non-negative integer, got ${String(attempt)}.`,
    );
  }
  const exponential = BASE_RECONNECT_DELAY_MS * 2 ** Math.min(attempt, 16);
  const delay = Math.min(MAX_RECONNECT_DELAY_MS, exponential);
  return delay / 2 + random() * (delay / 2);
}
