import { useId } from "react";

import type { Scoring } from "./scoring";
import { CONTROL, FIELDSET, LEGEND, NUMBER_INPUT, OPTION } from "./styles";

/** Props of {@link ScoringFields}. */
export interface ScoringFieldsProps {
  readonly format: Scoring;
  /** The text of the "Points to win" field, read only for a match. */
  readonly length: string;
  /** Whether a money game plays the Jacoby rule. */
  readonly jacoby: boolean;
  readonly onFormat: (format: Scoring) => void;
  readonly onLength: (text: string) => void;
  readonly onJacoby: (jacoby: boolean) => void;
  /** Whether the length is refused, and the alert that says why (`aria-describedby`). */
  readonly invalid: { readonly alertId: string } | null;
}

interface ScoringOptionProps {
  readonly name: string;
  readonly value: Scoring;
  readonly label: string;
  readonly format: Scoring;
  readonly onFormat: (format: Scoring) => void;
}

function ScoringOption({ name, value, label, format, onFormat }: ScoringOptionProps) {
  return (
    <label className={OPTION}>
      <input
        type="radio"
        name={name}
        value={value}
        checked={format === value}
        className={CONTROL}
        onChange={() => {
          onFormat(value);
        }}
      />
      {label}
    </label>
  );
}

/**
 * How the game is scored (BG-26, shared in BG-71): a match to 1 to 64 points, or a money
 * game with the optional Jacoby rule. The state, the length's check and the alert that
 * says why are the form's.
 */
export function ScoringFields({
  format,
  length,
  jacoby,
  onFormat,
  onLength,
  onJacoby,
  invalid,
}: ScoringFieldsProps) {
  const name = useId();
  return (
    <fieldset className={FIELDSET}>
      <legend className={LEGEND}>Scoring</legend>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <ScoringOption
          name={name}
          value="match"
          label="A match"
          format={format}
          onFormat={onFormat}
        />
        <label className={OPTION}>
          Points to win
          <input
            type="number"
            inputMode="numeric"
            min={1}
            max={64}
            step={1}
            value={length}
            disabled={format !== "match"}
            aria-invalid={invalid === null ? undefined : true}
            aria-describedby={invalid === null ? undefined : invalid.alertId}
            className={NUMBER_INPUT}
            onChange={(event) => {
              onLength(event.target.value);
            }}
          />
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <ScoringOption
          name={name}
          value="money"
          label="A money game"
          format={format}
          onFormat={onFormat}
        />
        <label className={OPTION}>
          <input
            type="checkbox"
            checked={jacoby}
            disabled={format !== "money"}
            className={CONTROL}
            onChange={(event) => {
              onJacoby(event.target.checked);
            }}
          />
          Jacoby rule: gammons count only after a double
        </label>
      </div>
    </fieldset>
  );
}
