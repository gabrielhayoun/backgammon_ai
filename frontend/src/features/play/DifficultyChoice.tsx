import { useId } from "react";

import type { Difficulty } from "../../shared/match";
import { DIFFICULTY_NOTE, difficultyName } from "./bot-text";
import { CONTROL, LEGEND, MUTED, OPTION } from "./styles";

/** Props of {@link DifficultyChoice}. */
export interface DifficultyChoiceProps {
  /** The levels the bot offers, the easiest first. */
  readonly levels: readonly Difficulty[];
  /** The level in force. */
  readonly value: Difficulty | null;
  readonly onChange: (difficulty: Difficulty) => void;
}

/**
 * The levels of a bot that has them (BG-68): a native radio group, under the bot's entry
 * while it is selected. It knows no bot and no model: the catalogue says which levels a
 * bot offers.
 */
export function DifficultyChoice({ levels, value, onChange }: DifficultyChoiceProps) {
  const group = useId();
  return (
    <fieldset className="mx-3 grid gap-1 border-l-2 border-ui-accent pl-3">
      <legend className={LEGEND}>Difficulty</legend>
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        {levels.map((level) => (
          <label key={level} className={OPTION}>
            <input
              type="radio"
              name={group}
              value={level}
              checked={value === level}
              className={CONTROL}
              onChange={() => {
                onChange(level);
              }}
            />
            {difficultyName(level)}
          </label>
        ))}
      </div>
      <p className={MUTED}>{DIFFICULTY_NOTE}</p>
    </fieldset>
  );
}
