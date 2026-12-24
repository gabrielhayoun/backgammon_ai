/**
 * Wire frames for tests, built from the golden protocol fixtures (BG-19): each fixture is
 * parsed with its generated schema, so tests start from values the server really sends,
 * and the builders change only what a scenario needs (a `seq`, a `turn_id`, an id).
 */

import { z } from "zod";

import { PROTOCOL_FIXTURES } from "../fixtures/protocol-fixtures";
import type { ErrorCode } from "../shared/api/generated/types.gen";
import {
  zDecisionRequiredMessage,
  zEventMessage,
  zMatchSnapshot,
  zServerMessage,
  zUserView,
} from "../shared/api/generated/zod.gen";
import { playGraph } from "./play-graphs";

/** A server message as it travels, after the generated schema has read it. */
export type WireServerMessage = z.output<typeof zServerMessage>;
/** An `event` message as it travels. */
export type WireEventMessage = z.output<typeof zEventMessage>;
/** A `decision_required` message as it travels. */
export type WireDecision = z.output<typeof zDecisionRequiredMessage>;
/** A match snapshot as REST and the `snapshot` message carry it. */
export type WireSnapshot = z.output<typeof zMatchSnapshot>;

/**
 * Finds a golden fixture's value.
 *
 * @param id - The fixture's id, such as `decision-play`.
 * @returns Its value, exactly as it travels.
 * @throws Error when no fixture has that id.
 */
export function fixtureValue(id: string): unknown {
  const fixture = PROTOCOL_FIXTURES.fixtures.find((candidate) => candidate.id === id);
  if (fixture === undefined) {
    throw new Error(`No protocol fixture is named ${id}.`);
  }
  return fixture.value;
}

/** The ids of the fixtures whose schema is `ServerMessage`. */
export const SERVER_MESSAGE_FIXTURE_IDS: readonly string[] = PROTOCOL_FIXTURES.fixtures
  .filter((fixture) => fixture.schema === "ServerMessage")
  .map((fixture) => fixture.id);

/**
 * A server message fixture, parsed.
 *
 * @param id - A fixture whose schema is `ServerMessage`.
 * @returns The parsed message.
 */
export function serverFixture(id: string): WireServerMessage {
  return zServerMessage.parse(fixtureValue(id));
}

/**
 * An `event` message from a fixture, with another `seq`.
 *
 * @param id - An event fixture, such as `event-dice-rolled`.
 * @param seq - The `seq` it should carry.
 * @returns The event message.
 */
export function eventFrame(id: string, seq: number): WireEventMessage {
  return { ...zEventMessage.parse(fixtureValue(id)), seq };
}

/**
 * A `decision_required` message from a fixture, with another `turn_id`.
 *
 * @param id - A decision fixture, such as `decision-turn`.
 * @param turnId - The `turn_id` it should carry.
 * @param side - The side that must act; the fixture's when left out.
 * @returns The decision message.
 */
export function decisionFrame(
  id: string,
  turnId: number,
  side?: "white" | "black",
): WireDecision {
  const decision = zDecisionRequiredMessage.parse(fixtureValue(id));
  return { ...decision, turn_id: turnId, side: side ?? decision.side };
}

/**
 * A match snapshot from a fixture, with another id and `seq`.
 *
 * @param seq - The snapshot's `seq`.
 * @param matchId - Its match id; the fixture's (`m-01a2a7ec`) when left out.
 * @returns The new match's snapshot (the `match-snapshot-new-match` fixture), changed.
 */
export function newMatchSnapshot(seq = 1, matchId = "m-01a2a7ec"): WireSnapshot {
  return {
    ...zMatchSnapshot.parse(fixtureValue("match-snapshot-new-match")),
    seq,
    match_id: matchId,
  };
}

/**
 * The `snapshot` message of a fixture, with another `seq`.
 *
 * @param seq - The snapshot's `seq`.
 * @returns A `snapshot` message whose match stands after a taken double.
 */
export function snapshotFrame(seq: number): WireServerMessage {
  const message = serverFixture("snapshot-after-a-taken-double");
  if (message.type !== "snapshot") {
    throw new Error("The snapshot fixture is not a snapshot message.");
  }
  return { ...message, snapshot: { ...message.snapshot, seq } };
}

/** The guest of the fixtures, Alice, who plays White against Random. */
export const GUEST_ALICE = zUserView.parse(fixtureValue("user-guest"));

/** A `presence` message. */
export function presenceFrame(
  white: "online" | "offline",
  black: "online" | "offline",
): WireServerMessage {
  return { type: "presence", white, black };
}

/** An `ack` message. */
export function ackFrame(cmdId: string, duplicate = false): WireServerMessage {
  return { type: "ack", cmd_id: cmdId, duplicate };
}

/** An `error` message. */
export function errorFrame(
  cmdId: string | null,
  code: ErrorCode,
  message = "refused",
): WireServerMessage {
  return { type: "error", cmd_id: cmdId, code, message };
}

/**
 * The roll of a graph fixture (BG-27): a `dice_rolled` event whose state holds the
 * fixture's position, its roller on turn with its dice, and a centred cube.
 *
 * @param graphId - A fixture of `play-graphs.json`, such as `hit-or-not`.
 * @param seq - The event's `seq`.
 * @returns The event message.
 */
export function graphRollFrame(graphId: string, seq: number): WireEventMessage {
  const fixture = playGraph(graphId);
  const [first, second] = fixture.dice;
  const base = eventFrame("event-dice-rolled", seq);
  return {
    ...base,
    event: { type: "dice_rolled", side: fixture.roller, dice: [first, second] },
    state: {
      ...base.state,
      phase: "awaiting_play",
      game: {
        board: fixture.wireBoard,
        turn: fixture.roller,
        cube: { value: 1, owner: null },
        dice: [first, second],
        position_id: fixture.positionId,
      },
    },
  };
}

/**
 * The play decision of a graph fixture (BG-27), for its roller.
 *
 * @param graphId - A fixture of `play-graphs.json`.
 * @param turnId - The decision's `turn_id`.
 * @returns The decision message, carrying the fixture's graph.
 */
export function graphPlayFrame(graphId: string, turnId: number): WireDecision {
  const fixture = playGraph(graphId);
  return {
    ...decisionFrame("decision-play", turnId, fixture.roller),
    graph: fixture.wireGraph,
  };
}

/**
 * A hot-seat match's snapshot: the new match of the fixtures, with Alice in both seats.
 *
 * @param seq - The snapshot's `seq`.
 * @returns The snapshot.
 */
export function hotSeatSnapshot(seq = 1): WireSnapshot {
  const snapshot = newMatchSnapshot(seq);
  return { ...snapshot, seats: { white: GUEST_ALICE, black: GUEST_ALICE } };
}
