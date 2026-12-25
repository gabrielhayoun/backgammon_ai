import { describeErrorCode } from "../api/error-messages";
import type { WireIssue } from "../api/wire";
import type { ErrorCode } from "../match/match-types";

/** Something the player or the watcher should know, until dismissed or replaced. */
export type SessionNotice =
  /** The server refused a command, or a frame of this page. */
  | { readonly kind: "refusal"; readonly code: ErrorCode; readonly text: string }
  /** The server sent a frame this page could not read; the issues are for developers. */
  | {
      readonly kind: "invalid-frame";
      readonly text: string;
      readonly issues: readonly WireIssue[];
    };

const UNREADABLE_FRAME =
  "The server sent something this page can't read. If the game looks wrong, reload the page.";

/**
 * The notice of a server refusal.
 *
 * @param code - The error code the server sent.
 * @returns The notice, with the code's sentence.
 */
export function refusalNotice(code: ErrorCode): SessionNotice {
  return { kind: "refusal", code, text: describeErrorCode(code) };
}

/**
 * The notice of a frame this page could not read.
 *
 * @param issues - What the schema or the mappers refused.
 * @returns The notice.
 */
export function invalidFrameNotice(issues: readonly WireIssue[]): SessionNotice {
  return { kind: "invalid-frame", text: UNREADABLE_FRAME, issues };
}
