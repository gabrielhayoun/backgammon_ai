import { parseWire, type WireIssue } from "../api/wire";
import { zServerMessage } from "../api/generated/zod.gen";
import { toServerMessage, WireMappingError } from "./match-mapping";
import type { ServerMessage } from "./match-types";

/** The outcome of {@link parseServerFrame}: the message, or every issue found. */
export type ServerFrameResult =
  | { readonly ok: true; readonly message: ServerMessage }
  | { readonly ok: false; readonly issues: readonly WireIssue[] };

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

/**
 * Reads one frame of the match socket (ADR-006, TY405): decodes its JSON, parses it with
 * the generated `zServerMessage` schema, then maps it to the match's domain types. A
 * frame that fails any step is reported with its issues and never becomes a message.
 *
 * @param text - The frame's text.
 * @returns The message, or the issues, each naming its field (`value` for the whole
 *   frame): JSON that does not decode, what the schema refuses, and what the mappers
 *   refuse (a decision whose graph does not match its kind, an impossible board, a cube
 *   that is not a power of two).
 */
export function parseServerFrame(text: string): ServerFrameResult {
  const decoded = decodeJson(text);
  if (!decoded.ok) {
    return {
      ok: false,
      issues: [{ path: ROOT, message: `Invalid JSON: ${decoded.message}` }],
    };
  }
  const parsed = parseWire(zServerMessage, decoded.value);
  if (!parsed.ok) {
    return { ok: false, issues: parsed.issues };
  }
  try {
    return { ok: true, message: toServerMessage(parsed.value) };
  } catch (error) {
    if (error instanceof WireMappingError) {
      return { ok: false, issues: [{ path: error.path, message: error.detail }] };
    }
    throw error;
  }
}
