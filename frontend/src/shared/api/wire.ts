/**
 * Reading values from the wire (ADR-006, TY405): every WebSocket frame and REST body is
 * parsed with its generated Zod schema before the app sees it, and a value that does not
 * match is reported, never cast into shape (TZ103).
 *
 * @packageDocumentation
 */

import type { z } from "zod";

/** One problem found in a value from the wire: the faulty field and what was wrong. */
export interface WireIssue {
  /** The field, such as `cmd_id` or `state.game.dice[1]`; `value` is the whole value. */
  readonly path: string;
  /** Zod's message, such as `Invalid input: expected number, received string`. */
  readonly message: string;
}

/** The outcome of {@link parseWire}: the value, or every issue found. */
export type WireParseResult<T> =
  | { readonly ok: true; readonly value: T }
  | { readonly ok: false; readonly issues: readonly WireIssue[] };

const ROOT_PATH = "value";

function formatPath(path: readonly PropertyKey[]): string {
  const text = path
    .map((key, index) =>
      typeof key === "number"
        ? `[${String(key)}]`
        : `${index === 0 ? "" : "."}${String(key)}`,
    )
    .join("");
  return text === "" ? ROOT_PATH : text;
}

/**
 * Parses an untrusted value, such as a decoded WebSocket frame, with a generated schema.
 *
 * @param schema - A schema from `generated/zod.gen.ts`, such as `zServerMessage`.
 * @param value - Any value; typically parsed JSON.
 * @returns The value as the schema reads it, or every issue found, each naming its
 *   field.
 */
export function parseWire<T>(schema: z.ZodType<T>, value: unknown): WireParseResult<T> {
  const result = schema.safeParse(value);
  if (result.success) {
    return { ok: true, value: result.data };
  }
  return {
    ok: false,
    issues: result.error.issues.map((issue) => ({
      path: formatPath(issue.path),
      message: issue.message,
    })),
  };
}

/**
 * Formats an issue as one line, `<path>: <message>`.
 *
 * @param issue - An issue returned by {@link parseWire}.
 * @returns The line to show in an error or a log.
 */
export function formatWireIssue(issue: WireIssue): string {
  return `${issue.path}: ${issue.message}`;
}
