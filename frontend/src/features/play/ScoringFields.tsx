import type { Dispatch } from "react";

import type { NewGameAction, NewGameChoice, Scoring } from "./new-game";
import { CONTROL, FIELDSET, LEGEND, NUMBER_INPUT, OPTION } from "./styles";

/** Props of {@link ScoringFields}. */
export interface ScoringFieldsProps {
  readonly choice: NewGameChoice;
  readonly dispatch: Dispatch<NewGameAction>;
  /** Whether the length is refused, and the alert that says why (`aria-describedby`). */
  readonly invalid: { readonly alertId: string } | null;
}

interface ScoringOptionProps {
  readonly value: Scoring;
  readonly label: string;
  readonly choice: NewGameChoice;
  readonly dispatch: Dispatch<NewGameAction>;
}

function ScoringOption({ value, label, choice, dispatch }: ScoringOptionProps) {
  return (
    <label className={OPTION}>
      <input
        type="radio"
        name="format"
        value={value}
        checked={choice.format === value}
        className={CONTROL}
        onChange={() => {
          dispatch({ type: "choose-format", format: value });
        }}
      />
      {label}
    </label>
  );
}

/**
 * How the game is scored (BG-26): a match to 1 to 64 points, or a money game with the
 * optional Jacoby rule. The length's check and the alert that says why are the form's.
 */
export function ScoringFields({ choice, dispatch, invalid }: ScoringFieldsProps) {
  return (
    <fieldset className={FIELDSET}>
      <legend className={LEGEND}>Scoring</legend>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <ScoringOption
          value="match"
          label="A match"
          choice={choice}
          dispatch={dispatch}
        />
        <label className={OPTION}>
          Points to win
          <input
            type="number"
            inputMode="numeric"
            min={1}
            max={64}
            step={1}
            value={choice.length}
            disabled={choice.format !== "match"}
            aria-invalid={invalid === null ? undefined : true}
            aria-describedby={invalid === null ? undefined : invalid.alertId}
            className={NUMBER_INPUT}
            onChange={(event) => {
              dispatch({ type: "set-length", text: event.target.value });
            }}
          />
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <ScoringOption
          value="money"
          label="A money game"
          choice={choice}
          dispatch={dispatch}
        />
        <label className={OPTION}>
          <input
            type="checkbox"
            checked={choice.jacoby}
            disabled={choice.format !== "money"}
            className={CONTROL}
            onChange={(event) => {
              dispatch({ type: "set-jacoby", jacoby: event.target.checked });
            }}
          />
          Jacoby rule: gammons count only after a double
        </label>
      </div>
    </fieldset>
  );
}
