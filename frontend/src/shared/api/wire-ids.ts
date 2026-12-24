/**
 * The ids of the wire, branded (TY107): a match id and a user id are both strings on the
 * wire, and a turn id and a play id both numbers, but the compiler keeps each kind
 * apart. Each guard accepts exactly what the generated schema of its wire type accepts,
 * so the formats come from the contract (ADR-006), never from a copy in TypeScript.
 *
 * The mappers brand a field of a value that `parseWire` has already parsed; they throw
 * on a value that is not an id of their kind, which a parsed value never holds.
 *
 * @packageDocumentation
 */

import { zCommandId, zIdentifier, zPlayId, zTurnId } from "./generated/zod.gen";

declare const matchIdBrand: unique symbol;
declare const userIdBrand: unique symbol;
declare const commandIdBrand: unique symbol;
declare const turnIdBrand: unique symbol;
declare const playIdBrand: unique symbol;

/** A match's id: 1 to 64 characters among letters, digits, `_` and `-`. */
export type MatchId = string & { readonly [matchIdBrand]: true };

/** A user's id, a guest's, an account's or a bot's: written as a match id is. */
export type UserId = string & { readonly [userIdBrand]: true };

/** A command's id: a lower-case UUIDv7 that the client creates before the first send. */
export type CommandId = string & { readonly [commandIdBrand]: true };

/** The id of a decision, from 0, which the command that answers it echoes. */
export type TurnId = number & { readonly [turnIdBrand]: true };

/** A legal play's id in its graph, from 0: what `submit_play` sends. */
export type PlayId = number & { readonly [playIdBrand]: true };

/**
 * Tells whether a value is a match id.
 *
 * @param value - Any value.
 * @returns `true` when the contract's `Identifier` schema accepts it.
 */
export function isMatchId(value: unknown): value is MatchId {
  return zIdentifier.safeParse(value).success;
}

/**
 * Tells whether a value is a user id.
 *
 * @param value - Any value.
 * @returns `true` when the contract's `Identifier` schema accepts it.
 */
export function isUserId(value: unknown): value is UserId {
  return zIdentifier.safeParse(value).success;
}

/**
 * Tells whether a value is a command id.
 *
 * @param value - Any value.
 * @returns `true` when the contract's `CommandId` schema accepts it.
 */
export function isCommandId(value: unknown): value is CommandId {
  return zCommandId.safeParse(value).success;
}

/**
 * Tells whether a value is a turn id.
 *
 * @param value - Any value.
 * @returns `true` when the contract's `TurnId` schema accepts it.
 */
export function isTurnId(value: unknown): value is TurnId {
  return zTurnId.safeParse(value).success;
}

/**
 * Tells whether a value is a play id.
 *
 * @param value - Any value.
 * @returns `true` when the contract's `PlayId` schema accepts it.
 */
export function isPlayId(value: unknown): value is PlayId {
  return zPlayId.safeParse(value).success;
}

function branded<T extends string | number, B extends T>(
  value: T,
  is: (candidate: unknown) => candidate is B,
  kind: string,
): B {
  if (!is(value)) {
    const shown = typeof value === "string" ? JSON.stringify(value) : String(value);
    throw new RangeError(`Not a valid ${kind}: ${shown}.`);
  }
  return value;
}

/**
 * Brands a parsed match id.
 *
 * @param value - The `match_id` of a parsed value.
 * @returns The same text, as a {@link MatchId}.
 * @throws RangeError when the text is not a match id.
 */
export function toMatchId(value: string): MatchId {
  return branded(value, isMatchId, "match id");
}

/**
 * Brands a parsed user id.
 *
 * @param value - The `id` of a parsed user.
 * @returns The same text, as a {@link UserId}.
 * @throws RangeError when the text is not a user id.
 */
export function toUserId(value: string): UserId {
  return branded(value, isUserId, "user id");
}

/**
 * Brands a parsed command id.
 *
 * @param value - The `cmd_id` of a parsed message.
 * @returns The same text, as a {@link CommandId}.
 * @throws RangeError when the text is not a command id.
 */
export function toCommandId(value: string): CommandId {
  return branded(value, isCommandId, "command id");
}

/**
 * Brands a parsed turn id.
 *
 * @param value - The `turn_id` of a parsed message.
 * @returns The same number, as a {@link TurnId}.
 * @throws RangeError when the number is not a turn id.
 */
export function toTurnId(value: number): TurnId {
  return branded(value, isTurnId, "turn id");
}

/**
 * Brands a parsed play id.
 *
 * @param value - The `id` of a parsed play, or the `play_id` of a leaf.
 * @returns The same number, as a {@link PlayId}.
 * @throws RangeError when the number is not a play id.
 */
export function toPlayId(value: number): PlayId {
  return branded(value, isPlayId, "play id");
}
