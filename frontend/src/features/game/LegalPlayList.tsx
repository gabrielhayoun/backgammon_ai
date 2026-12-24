import type { PlayId } from "../../shared/api";
import { formatMoves, type PlayGraph } from "../../shared/match";
import { OUTLINED_BUTTON } from "./styles";

/** Props of {@link LegalPlayList}. */
export interface LegalPlayListProps {
  /** The legal-move graph of the roll, from the play decision. */
  readonly graph: PlayGraph;
  /** While a command answers the decision. */
  readonly disabled: boolean;
  /** Called with the id of the play chosen, which `submit_play` sends. */
  readonly onPlay: (playId: PlayId) => void;
}

/**
 * TEMPORARY, until BG-27: the legal plays of the roll as a list of buttons, so a game can
 * be played from end to end before the move input exists. BG-27 replaces it with moves
 * made on the board, walking the same graph, and deletes this file and its test. It
 * lists the server's plays and implements no rule (ADR-003).
 */
export function LegalPlayList({ graph, disabled, onPlay }: LegalPlayListProps) {
  return (
    <div className="grid gap-2">
      <p className="text-sm text-ui-text-muted">
        Until checkers can be moved on the board, choose a whole play here.
      </p>
      <ul
        aria-label="Legal plays"
        className="flex max-h-64 flex-wrap content-start gap-2 overflow-y-auto"
      >
        {graph.plays.map((play) => (
          <li key={play.id}>
            <button
              type="button"
              disabled={disabled}
              className={OUTLINED_BUTTON}
              onClick={() => {
                onPlay(play.id);
              }}
            >
              {`Play ${formatMoves(play.moves)}`}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
