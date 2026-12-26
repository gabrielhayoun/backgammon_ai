/**
 * A replay that comes from a file, not from the server (BG-76): the landing page's
 * recorded match is the replay endpoint's frame format, written by
 * `backend/server/scripts/record_landing_match.py`. It is read as any replay is (TY405):
 * the generated Zod schema, then the mapper that checks the numbering of the frames.
 *
 * @packageDocumentation
 */

import { toReplayPage } from "../match/history-mapping";
import { WireMappingError } from "../match/match-mapping";
import type { Replay } from "../match/match-types";
import { zMatchReplay } from "./generated/zod.gen";
import { formatWireIssue, parseWire } from "./wire";

/**
 * Reads a whole replay out of parsed JSON: one page that holds every frame.
 *
 * @param json - The parsed file: a `MatchReplay` of the wire.
 * @returns The replay, with its frames mapped to domain values.
 * @throws WireMappingError naming the faulty field when the value is not a `MatchReplay`,
 *   its frames are not numbered from 1 without gaps, it has a next page, or it does not
 *   hold as many frames as its `version`.
 */
export function readReplay(json: unknown): Replay {
  const parsed = parseWire(zMatchReplay, json);
  if (!parsed.ok) {
    throw new WireMappingError(
      "replay",
      parsed.issues.map((issue) => formatWireIssue(issue)).join("; "),
    );
  }
  const page = toReplayPage(parsed.value, 0);
  if (page.nextAfter !== null) {
    throw new WireMappingError("next_after", "a recorded replay is one whole page");
  }
  if (page.frames.length !== page.version) {
    throw new WireMappingError(
      "version",
      `the replay has ${String(page.frames.length)} frames, but its version is ${String(page.version)}`,
    );
  }
  return {
    matchId: page.matchId,
    seats: page.seats,
    settings: page.settings,
    status: page.status,
    version: page.version,
    frames: page.frames,
  };
}
