import type { BoardPosition, Side } from "../../domain/board";
import type { NotatedMove } from "../../domain/move";

/**
 * A movement the board plays once, after it draws its new state (BG-28): `id` tells one
 * motion from the next, so a board that renders again does not replay it.
 */
export type BoardMotion =
  /** One checker move, drawn from `before`: the checker hops, a hit checker flies. */
  | {
      readonly id: number;
      readonly kind: "move";
      readonly side: Side;
      readonly move: NotatedMove;
      readonly before: BoardPosition;
      readonly durationMs: number;
    }
  /** The dice on the board tumble into place. */
  | { readonly id: number; readonly kind: "dice"; readonly durationMs: number };
