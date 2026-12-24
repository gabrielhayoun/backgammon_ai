import { useState } from "react";

import {
  moveInput,
  type MoveInputAction,
  type MoveInputState,
  startMoveInput,
} from "../../domain/move";
import type { PlayId, TurnId } from "../../shared/api";
import type { PlayGraph } from "../../shared/match";

/** The play decision the input walks: its turn and its graph. */
export interface PlayToWalk {
  readonly turnId: TurnId;
  readonly graph: PlayGraph;
}

interface Stored {
  readonly turnId: TurnId;
  readonly state: MoveInputState<PlayId>;
}

/**
 * Keeps the move input of the pending play decision (TY715): one reducer state per
 * turn. A state stored for another turn is ignored, so a new decision starts fresh (with
 * its forced moves) without remounting the board, and a decision sent again for the same
 * turn keeps the moves made (BG-27, spec Q005).
 *
 * @param play - The pending play decision, or `null` when none is pending.
 * @returns The input's state (`null` without a play decision) and its dispatcher.
 */
export function useMoveInput(
  play: PlayToWalk | null,
): readonly [MoveInputState<PlayId> | null, (action: MoveInputAction) => void] {
  const [stored, setStored] = useState<Stored | null>(null);
  const state =
    play === null
      ? null
      : stored?.turnId === play.turnId
        ? stored.state
        : startMoveInput(play.graph);
  const dispatch = (action: MoveInputAction) => {
    if (play === null) {
      return;
    }
    setStored((previous) => ({
      turnId: play.turnId,
      state: moveInput(
        previous?.turnId === play.turnId ? previous.state : startMoveInput(play.graph),
        action,
      ),
    }));
  };
  return [state, dispatch];
}
