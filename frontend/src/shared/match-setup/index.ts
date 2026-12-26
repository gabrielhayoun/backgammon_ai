/**
 * The pieces of a match's setup that the new-game page and the arena share (BG-68, shared
 * in BG-71, because a feature cannot import another feature): the bot picker over the
 * server's catalogue and its words, the scoring fields, and the length's check. They take
 * data and callbacks only; the pages own the state and the requests.
 *
 * @packageDocumentation
 */

export type { BotOptionProps } from "./BotOption";
export { BotOption } from "./BotOption";
export type { BotPickerProps, CatalogueView } from "./BotPicker";
export { BotPicker } from "./BotPicker";
export type { ChoiceRowProps } from "./ChoiceRow";
export { ChoiceRow } from "./ChoiceRow";
export type { DifficultyChoiceProps } from "./DifficultyChoice";
export { DifficultyChoice } from "./DifficultyChoice";
export {
  difficultyName,
  HOT_SEAT_NOTE,
  ratingsNote,
  ratingText,
  signedPoints,
  UNAVAILABLE_NOTE,
} from "./bot-text";
export type { MatchLengthResult, Scoring } from "./scoring";
export { parseMatchLength } from "./scoring";
export type { ScoringFieldsProps } from "./ScoringFields";
export { ScoringFields } from "./ScoringFields";
export { CONTROL, FIELDSET, LEGEND, MUTED, NUMBER_INPUT, OPTION } from "./styles";
export type { BotCatalogueState } from "./use-bot-catalogue";
export { useBotCatalogue } from "./use-bot-catalogue";
