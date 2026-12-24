/**
 * Command ids (ADR-005): each game command carries a UUIDv7 that the client creates
 * before the first send and keeps when it sends the command again, so a retry is always
 * safe. A UUIDv7 (RFC 9562) starts with the Unix time in milliseconds, so ids sort by
 * time, which keeps the server's unique index compact.
 *
 * @packageDocumentation
 */

import { type CommandId, toCommandId } from "../api/wire-ids";

/** The largest time a UUIDv7 can hold: 48 bits of milliseconds. */
const MAX_TIME = 2 ** 48 - 1;

/** Bytes 6 to 15 are random, but for the version and the variant bits. */
const RANDOM_BYTES = 10;

const VERSION_7 = 0x70;
const VARIANT_RFC_9562 = 0x80;

function hex(bytes: Uint8Array, from: number, to: number): string {
  return Array.from(bytes.subarray(from, to), (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
}

/**
 * Creates a UUIDv7 command id.
 *
 * @param nowMs - The Unix time in milliseconds, an integer from 0 to 2^48 − 1.
 * @param fillRandom - Fills an array with random bytes, such as
 *   `crypto.getRandomValues`.
 * @returns The id in canonical lower-case text, such as
 *   `01a2a7ec-2200-7a4e-8f21-3b6d9c0e5a17`, branded after the contract's check.
 * @throws RangeError when `nowMs` is not a time a UUIDv7 can hold.
 */
export function createCommandId(
  nowMs: number,
  fillRandom: (bytes: Uint8Array<ArrayBuffer>) => void,
): CommandId {
  if (!Number.isInteger(nowMs) || nowMs < 0 || nowMs > MAX_TIME) {
    throw new RangeError(
      `A UUIDv7 holds a time from 0 to 2^48 - 1 milliseconds, got ${String(nowMs)}.`,
    );
  }
  const bytes = new Uint8Array(16);
  fillRandom(bytes.subarray(16 - RANDOM_BYTES));
  // The 48-bit timestamp, big-endian, in bytes 0 to 5 (2^48 exceeds 32-bit shifts).
  let time = nowMs;
  for (let index = 5; index >= 0; index -= 1) {
    bytes[index] = time % 256;
    time = Math.floor(time / 256);
  }
  bytes[6] = VERSION_7 | ((bytes[6] ?? 0) & 0x0f);
  bytes[8] = VARIANT_RFC_9562 | ((bytes[8] ?? 0) & 0x3f);
  const text = [
    hex(bytes, 0, 4),
    hex(bytes, 4, 6),
    hex(bytes, 6, 8),
    hex(bytes, 8, 10),
    hex(bytes, 10, 16),
  ].join("-");
  return toCommandId(text);
}

/**
 * Creates a command id from the clock and the Web Crypto API.
 *
 * @returns A new UUIDv7 command id.
 */
export function randomCommandId(): CommandId {
  return createCommandId(Date.now(), (bytes) => {
    crypto.getRandomValues(bytes);
  });
}
