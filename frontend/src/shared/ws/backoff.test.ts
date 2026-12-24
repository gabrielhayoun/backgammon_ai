import fc from "fast-check";
import { describe, expect, it } from "vitest";

import { MAX_RECONNECT_DELAY_MS, reconnectDelay } from "./backoff";

describe("reconnectDelay", () => {
  it.each([
    { attempt: 0, low: 250, high: 500 },
    { attempt: 1, low: 500, high: 1000 },
    { attempt: 2, low: 1000, high: 2000 },
    { attempt: 5, low: 8000, high: 16_000 },
    { attempt: 6, low: 15_000, high: 30_000 },
    { attempt: 40, low: 15_000, high: 30_000 },
  ])(
    "waits $low to $high ms before attempt $attempt's reconnection",
    ({ attempt, low, high }) => {
      expect(reconnectDelay(attempt, () => 0)).toBe(low);
      expect(reconnectDelay(attempt, () => 0.999_999)).toBeCloseTo(high, -1);
      expect(reconnectDelay(attempt, () => 0.5)).toBe((low + high) / 2);
    },
  );

  it("never exceeds the cap and never reconnects at once", () => {
    fc.assert(
      fc.property(
        fc.nat({ max: 1000 }),
        fc.double({ min: 0, max: 1, maxExcluded: true, noNaN: true }),
        (attempt, random) => {
          const delay = reconnectDelay(attempt, () => random);
          expect(delay).toBeGreaterThanOrEqual(250);
          expect(delay).toBeLessThanOrEqual(MAX_RECONNECT_DELAY_MS);
        },
      ),
    );
  });

  it.each([-1, 1.5, Number.NaN])("refuses the attempt %j", (attempt) => {
    expect(() => reconnectDelay(attempt, () => 0)).toThrow(RangeError);
  });
});
