import type { MatchState } from "../../shared/match";
import { crawfordText, scoreText } from "./game-room-text";
import { BADGE } from "./styles";

/** Props of {@link ScoreBoard}. */
export interface ScoreBoardProps {
  readonly match: MatchState;
}

/** The score and the match's length, with a badge during the Crawford game. */
export function ScoreBoard({ match }: ScoreBoardProps) {
  const crawford = crawfordText(match);
  return (
    <div className="flex flex-wrap items-center gap-2">
      <p>{scoreText(match)}</p>
      {crawford === null ? null : <span className={BADGE}>{crawford}</span>}
    </div>
  );
}
