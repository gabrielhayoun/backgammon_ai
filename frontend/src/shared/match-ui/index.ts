/**
 * What the game room, the history, the replay and the arena's watch view show alike (BG-26,
 * shared in BG-45 and BG-71): the words of a match (titles, the score, event lines, the
 * outcome), the score and player-card panels, the moves tab, and the classes of the panels and buttons. A feature cannot
 * import another feature, so what two of them show lives here (spec BG-45, Q006).
 *
 * @packageDocumentation
 */

export type { MovesTabProps } from "./MovesTab";
export { MovesTab } from "./MovesTab";
export type { PlayerCardsProps } from "./PlayerCards";
export { PlayerCards } from "./PlayerCards";
export type { ScoreBoardProps } from "./ScoreBoard";
export { ScoreBoard } from "./ScoreBoard";
export {
  crawfordText,
  describeEvent,
  formatName,
  matchTitle,
  opponentOf,
  outcomeText,
  RESIGNATIONS,
  scoreText,
  SIDE_NAMES,
} from "./match-text";
export { BADGE, BUTTON, OUTLINED_BUTTON, PANEL } from "./styles";
