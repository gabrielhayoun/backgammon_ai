/**
 * The wire contract on the client (BG-25, ADR-006): reading values from the wire with
 * the generated Zod schemas, and the branded ids they carry (TY107). The generated
 * client itself, in `generated/` (the SDK, the Zod schemas, the TanStack Query options),
 * is regenerated with `make gen-types` and never edited by hand; generated DTOs become
 * domain types here, in `src/shared`, never inside that folder.
 *
 * @packageDocumentation
 */

export type { WireIssue, WireParseResult } from "./wire";
export { formatWireIssue, parseWire } from "./wire";
export type { CommandId, MatchId, PlayId, TurnId, UserId } from "./wire-ids";
export {
  isCommandId,
  isMatchId,
  isPlayId,
  isTurnId,
  isUserId,
  toCommandId,
  toMatchId,
  toPlayId,
  toTurnId,
  toUserId,
} from "./wire-ids";
