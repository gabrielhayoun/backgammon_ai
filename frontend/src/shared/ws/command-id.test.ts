import fc from "fast-check";
import { describe, expect, it } from "vitest";

import { isCommandId } from "../api";
import { zCommandId } from "../api/generated/zod.gen";
import { createCommandId, randomCommandId } from "./command-id";

// 2026-12-24T12:00:00.000Z, 0x01a2a7ec2200 in milliseconds: the time of the fixtures' ids.
const NOON = Date.UTC(2026, 11, 24, 12);

function fillWith(byte: number): (bytes: Uint8Array<ArrayBuffer>) => void {
  return (bytes) => {
    bytes.fill(byte);
  };
}

describe("createCommandId", () => {
  it("writes the time, the version and the variant at their places", () => {
    const id = createCommandId(NOON, fillWith(0x00));

    expect(id).toBe("01a2a7ec-2200-7000-8000-000000000000");
  });

  it("fills every other bit from the random source, in lower case", () => {
    const id = createCommandId(NOON, fillWith(0xff));

    expect(id).toBe("01a2a7ec-2200-7fff-bfff-ffffffffffff");
  });

  it("asks the random source for the bytes after the timestamp", () => {
    const requested: number[] = [];

    createCommandId(NOON, (bytes) => {
      requested.push(bytes.length);
    });

    expect(requested).toEqual([10]);
  });

  it("makes ids that the contract accepts, whatever the time and the randomness", () => {
    fc.assert(
      fc.property(
        fc.integer({ min: 0, max: 2 ** 48 - 1 }),
        fc.uint8Array({ minLength: 10, maxLength: 10 }),
        (now, random) => {
          const id = createCommandId(now, (bytes) => {
            bytes.set(random);
          });
          expect(zCommandId.safeParse(id).success).toBe(true);
          expect(isCommandId(id)).toBe(true);
        },
      ),
    );
  });

  it("orders ids by time", () => {
    fc.assert(
      fc.property(
        fc.integer({ min: 0, max: 2 ** 48 - 2 }),
        fc.integer({ min: 1, max: 1000 }),
        (earlier, gap) => {
          const first = createCommandId(earlier, fillWith(0xff));
          const second = createCommandId(
            Math.min(earlier + gap, 2 ** 48 - 1),
            fillWith(0),
          );
          expect(first < second).toBe(true);
        },
      ),
    );
  });

  it.each([-1, 2 ** 48, 1.5, Number.NaN])("refuses the time %j", (now) => {
    expect(() => createCommandId(now, fillWith(0))).toThrow(RangeError);
  });
});

describe("randomCommandId", () => {
  it("makes a valid id from the clock and the Web Crypto API", () => {
    expect(isCommandId(randomCommandId())).toBe(true);
  });

  it("makes a different id each time", () => {
    const ids = new Set(Array.from({ length: 50 }, () => randomCommandId()));

    expect(ids.size).toBe(50);
  });
});
