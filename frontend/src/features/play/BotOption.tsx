import type { BotEntry, Difficulty } from "../../shared/match";
import { ratingText, UNAVAILABLE_NOTE } from "./bot-text";
import { ChoiceRow } from "./ChoiceRow";
import { DifficultyChoice } from "./DifficultyChoice";

/** Props of {@link BotOption}. */
export interface BotOptionProps {
  readonly bot: BotEntry;
  /** The radio group's `name`. */
  readonly group: string;
  readonly selected: boolean;
  /** The level in force, read while the bot is selected and offers levels. */
  readonly difficulty: Difficulty | null;
  readonly onSelect: (id: string) => void;
  readonly onDifficulty: (difficulty: Difficulty) => void;
}

/**
 * One bot of the picker (BG-68): its name, its summary and its rating as text when it has
 * one, disabled with a sentence when the catalogue says it is not available, and, while it
 * is selected and offers levels, the levels. Everything shown comes from the catalogue.
 */
export function BotOption({
  bot,
  group,
  selected,
  difficulty,
  onSelect,
  onDifficulty,
}: BotOptionProps) {
  const notes = [
    bot.summary,
    ...(bot.rating === null ? [] : [ratingText(bot.rating)]),
    ...(bot.available ? [] : [UNAVAILABLE_NOTE]),
  ];
  return (
    <ChoiceRow
      group={group}
      value={bot.id}
      selected={selected}
      disabled={!bot.available}
      title={bot.name}
      notes={notes}
      onSelect={() => {
        onSelect(bot.id);
      }}
    >
      {selected && bot.difficulties.length > 0 ? (
        <DifficultyChoice
          levels={bot.difficulties}
          value={difficulty}
          onChange={onDifficulty}
        />
      ) : null}
    </ChoiceRow>
  );
}
