/**
 * Moving checkers (BG-27): `MoveGraph`, a walk through the server's legal-move graph;
 * the `move-input` reducer that turns presses, drags, keys and typed notation into
 * steps of that walk; notation; drawing moves on a position; and the conversions
 * between the mover's pip numbers and the board's targets. Pure TypeScript, and no rules
 * of backgammon: the graph is the rules (ADR-003).
 *
 * @packageDocumentation
 */

export type {
  Destination,
  GraphMove,
  MoveGraphEdge,
  MoveGraphInput,
  MoveGraphNode,
  Route,
} from "./move-graph";
export { checkMoveGraph, MoveGraph } from "./move-graph";
export type { CheckerFlight } from "./move-flights";
export { checkerFlights } from "./move-flights";
export type {
  InputOutcome,
  InputView,
  MoveInputAction,
  MoveInputState,
} from "./move-input";
export { inputView, moveInput, startMoveInput } from "./move-input";
export type { NotatedMove, NotationError, NotationResult } from "./move-notation";
export { formatMove, formatMoves, formatRoute, resolveNotation } from "./move-notation";
export { positionAfter } from "./move-position";
export { pipOfTarget, targetOfPip } from "./move-targets";
