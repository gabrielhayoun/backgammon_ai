import type { CommandId, TurnId } from "../api/wire-ids";
import type { ClientMessage, HelloMessage } from "../api/generated/types.gen";
import { PROTOCOL_VERSION } from "../api/protocol-version";
import type { GameCommand } from "./match-types";

/**
 * The first frame of every connection, and of every resync (ADR-005).
 *
 * @param lastSeq - The `seq` of the last event the client applied; 0 for none.
 * @returns The `hello` message, in the version this client speaks.
 */
export function helloMessage(
  lastSeq: number,
): HelloMessage & { readonly type: "hello" } {
  return { type: "hello", protocol_version: PROTOCOL_VERSION, last_seq: lastSeq };
}

/**
 * Writes a game command as it travels.
 *
 * @param command - What the side does.
 * @param cmdId - The command's id, kept when it is sent again.
 * @param turnId - The `turn_id` of the decision it answers.
 * @returns The wire message.
 */
export function toClientMessage(
  command: GameCommand,
  cmdId: CommandId,
  turnId: TurnId,
): ClientMessage {
  const ids = { cmd_id: cmdId, turn_id: turnId };
  switch (command.type) {
    case "roll":
    case "offer_double":
    case "ready":
      return { type: command.type, ...ids };
    case "submit_play":
      return { type: command.type, ...ids, play_id: command.playId };
    case "respond_double":
      return { type: command.type, ...ids, response: command.response };
    case "offer_resign":
      return { type: command.type, ...ids, level: command.level };
    case "respond_resign":
      return { type: command.type, ...ids, accept: command.accept };
  }
}
