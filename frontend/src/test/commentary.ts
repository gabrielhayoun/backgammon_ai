/**
 * Lines a bot says, in their wire form and in the domain's, for tests (BG-69): built on
 * the golden fixtures of BG-66, so a test starts from messages the server really sends.
 * The bots are the fixtures' (a Claude model and the TD network): their names are text,
 * and no real model is ever called.
 */

import type { CommentaryView } from "../shared/api/generated/types.gen";
import { zUserView } from "../shared/api/generated/zod.gen";
import { toUserId } from "../shared/api";
import type { CommentaryLine } from "../shared/match";
import {
  eventFrame,
  GUEST_ALICE,
  newMatchSnapshot,
  snapshotFrame,
  type WireEventMessage,
  type WireServerMessage,
  type WireSnapshot,
} from "./protocol-frames";

/** Claude Opus 5.5, the bot of the commentary fixtures. */
export const CLAUDE = zUserView.parse({
  id: "bot-claude-opus-5-5",
  display_name: "Claude Opus 5.5",
  kind: "bot",
});

/** TD 2-ply, the network bot of the analysis fixture. */
export const TD_TWO_PLY = zUserView.parse({
  id: "bot-td-2ply",
  display_name: "TD 2-ply",
  kind: "bot",
});

/** A line as it travels: Claude's comment as Black, unless the test changes it. */
export function wireLine(
  seq: number,
  overrides: Partial<CommentaryView> = {},
): CommentaryView {
  return {
    seq,
    author: CLAUDE.id,
    side: "black",
    kind: "comment",
    text: `Comment on event ${String(seq)}.`,
    ...overrides,
  };
}

/** A line in the domain's form. */
export function line(
  seq: number,
  overrides: Partial<CommentaryLine> = {},
): CommentaryLine {
  return {
    seq,
    author: toUserId(CLAUDE.id),
    side: "black",
    kind: "comment",
    text: `Comment on event ${String(seq)}.`,
    ...overrides,
  };
}

/** A play's `event` message at `seq`, with the lines said with it. */
export function commentedEvent(
  seq: number,
  ...lines: readonly CommentaryView[]
): WireEventMessage {
  return { ...eventFrame("event-play-made", seq), commentary: [...lines] };
}

/**
 * A `snapshot` message at `seq` of Alice's match against Claude (the fixture's state, the
 * match against Claude's seats), with the recent lines the server sends with it.
 */
export function commentedSnapshot(
  seq: number,
  ...lines: readonly CommentaryView[]
): WireServerMessage {
  const message = snapshotFrame(seq);
  if (message.type !== "snapshot") {
    throw new Error("The snapshot fixture is not a snapshot message.");
  }
  return {
    ...message,
    snapshot: { ...message.snapshot, seats: { white: GUEST_ALICE, black: CLAUDE } },
    commentary: [...lines],
  };
}

/** A new match of Alice (White) against `bot` (Black), as REST serves it, at `seq`. */
export function matchAgainst(
  bot: typeof CLAUDE,
  seq = 1,
  matchId = "m-01a2a7ec",
): WireSnapshot {
  return {
    ...newMatchSnapshot(seq, matchId),
    seats: { white: GUEST_ALICE, black: bot },
  };
}

/** The golden `event-with-notice` fixture's line: a seat falls back to the heuristic bot. */
export function noticeLine(seq: number): CommentaryView {
  const [notice] = eventFrame("event-with-notice", seq).commentary;
  if (notice === undefined) {
    throw new Error("The notice fixture carries no line.");
  }
  return { ...notice, seq };
}
