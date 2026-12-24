import { useId } from "react";

import type { Decision, GameCommand, MatchState } from "../../shared/match";
import { actionsOf, decisionPrompt } from "./game-room-text";
import { LegalPlayList } from "./LegalPlayList";
import { BUTTON, OUTLINED_BUTTON, PANEL } from "./styles";

/** Props of {@link DecisionPanel}. */
export interface DecisionPanelProps {
  /** The decision this page owes. */
  readonly decision: Decision;
  /** The match, for the level of a resignation. */
  readonly match: MatchState | null;
  /** While a command answers the decision: the buttons wait. */
  readonly busy: boolean;
  /** Called with the command the player chose. */
  readonly onAct: (command: GameCommand) => void;
}

/**
 * The pending decision: what it asks, a button per action it lists (BG-27 turns these
 * into the action bar), and for a play, the temporary list of legal plays. Only the
 * server's `actions` become buttons; nothing here decides what is allowed (N001).
 */
export function DecisionPanel({ decision, match, busy, onAct }: DecisionPanelProps) {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className={PANEL}>
      <h2 id={headingId} className="text-xl font-bold">
        Your decision
      </h2>
      <p>{decisionPrompt(decision, match)}</p>
      {decision.kind === "play" ? (
        <LegalPlayList
          graph={decision.graph}
          disabled={busy}
          onPlay={(playId) => {
            onAct({ type: "submit_play", playId });
          }}
        />
      ) : null}
      <div className="flex flex-wrap gap-2">
        {actionsOf(decision.actions).map((action) => (
          <button
            key={action.label}
            type="button"
            disabled={busy}
            // Resigning is never the main action: its buttons are outlined.
            className={
              action.command.type === "offer_resign" ? OUTLINED_BUTTON : BUTTON
            }
            onClick={() => {
              onAct(action.command);
            }}
          >
            {action.label}
          </button>
        ))}
      </div>
    </section>
  );
}
