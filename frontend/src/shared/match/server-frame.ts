import type { z } from "zod";

import { parseWire, type WireIssue } from "../api/wire";
import { zServerMessage, zWatcherMessage } from "../api/generated/zod.gen";
import { toServerMessage, toWatcherMessage, WireMappingError } from "./match-mapping";
import type { ServerMessage, WatcherMessage } from "./match-types";

/** The outcome of reading a frame: the message, or every issue found. */
export type FrameResult<M> =
  | { readonly ok: true; readonly message: M }
  | { readonly ok: false; readonly issues: readonly WireIssue[] };

/** The outcome of {@link parseServerFrame}. */
export type ServerFrameResult = FrameResult<ServerMessage>;

/** The outcome of {@link parseWatcherFrame}. */
export type WatcherFrameResult = FrameResult<WatcherMessage>;

const ROOT = "value";

function decodeJson(text: string):
  | { readonly ok: true; readonly value: unknown }
  | {
      readonly ok: false;
      readonly message: string;
    } {
  try {
    const value: unknown = JSON.parse(text);
    return { ok: true, value };
  } catch (error) {
    return {
      ok: false,
      message: error instanceof SyntaxError ? error.message : "Invalid JSON",
    };
  }
}

function parseFrame<W, M>(
  text: string,
  schema: z.ZodType<W>,
  map: (wire: W) => M,
): FrameResult<M> {
  const decoded = decodeJson(text);
  if (!decoded.ok) {
    return {
      ok: false,
      issues: [{ path: ROOT, message: `Invalid JSON: ${decoded.message}` }],
    };
  }
  const parsed = parseWire(schema, decoded.value);
  if (!parsed.ok) {
    return { ok: false, issues: parsed.issues };
  }
  try {
    return { ok: true, message: map(parsed.value) };
  } catch (error) {
    if (error instanceof WireMappingError) {
      return { ok: false, issues: [{ path: error.path, message: error.detail }] };
    }
    throw error;
  }
}

/**
 * Reads one frame of a player's match socket (ADR-006, TY405): decodes its JSON, parses
 * it with the generated `zServerMessage` schema, then maps it to the match's domain
 * types. A frame that fails any step is reported with its issues and never becomes a
 * message.
 *
 * @param text - The frame's text.
 * @returns The message, or the issues, each naming its field (`value` for the whole
 *   frame): JSON that does not decode, what the schema refuses, and what the mappers
 *   refuse (a decision whose graph does not match its kind, an impossible board, a cube
 *   that is not a power of two).
 */
export function parseServerFrame(text: string): ServerFrameResult {
  return parseFrame(text, zServerMessage, toServerMessage);
}

/**
 * Reads one frame of a watcher's match socket (BG-67, BG-71) the same way, with
 * `zWatcherMessage`: the welcome is accepted, and a decision or an acknowledgement, which
 * a watcher is never sent, is a frame this page cannot read.
 *
 * @param text - The frame's text.
 * @returns The message, or the issues.
 */
export function parseWatcherFrame(text: string): WatcherFrameResult {
  return parseFrame(text, zWatcherMessage, toWatcherMessage);
}
