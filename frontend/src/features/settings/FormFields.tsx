import { useId } from "react";

import type { FieldText } from "../../domain/theme";
import { CONTROL } from "./styles";

/** Props of {@link TextInput}. */
export interface TextInputProps {
  /** The field's name, which is also its accessible name. */
  readonly label: string;
  /** What the theme holds now; shown unless the player has typed something else. */
  readonly value: string;
  /** What the player typed and why it is refused, when they edited the field. */
  readonly field: FieldText | undefined;
  readonly onChange: (text: string) => void;
  readonly inputMode?: "numeric" | "text";
  /** Extra classes for the input, such as a width. */
  readonly className?: string;
}

/**
 * A labelled text field that shows what the player typed, and says what is wrong with it
 * right below, naming the field (TY722): the input is marked invalid and described by
 * the message.
 */
export function TextInput({
  label,
  value,
  field,
  onChange,
  inputMode = "text",
  className = "",
}: TextInputProps) {
  const id = useId();
  const errorId = useId();
  const message = field?.message ?? null;
  return (
    <div className="grid gap-1">
      <label htmlFor={id} className="text-sm font-semibold">
        {label}
      </label>
      <input
        id={id}
        type="text"
        inputMode={inputMode}
        autoComplete="off"
        spellCheck={false}
        value={field?.text ?? value}
        aria-invalid={message !== null}
        aria-describedby={message === null ? undefined : errorId}
        className={`${CONTROL} ${className}`}
        onChange={(event) => {
          onChange(event.target.value);
        }}
      />
      {message === null ? null : (
        <p id={errorId} className="text-sm font-semibold">
          {label}: {message}
        </p>
      )}
    </div>
  );
}

/** One choice of a {@link SelectInput}. */
export interface SelectOption {
  readonly value: string;
  readonly name: string;
}

/** Props of {@link SelectInput}. */
export interface SelectInputProps {
  readonly label: string;
  readonly value: string;
  readonly options: readonly SelectOption[];
  readonly onChange: (value: string) => void;
}

/** A labelled native list of choices. */
export function SelectInput({ label, value, options, onChange }: SelectInputProps) {
  const id = useId();
  return (
    <div className="grid gap-1">
      <label htmlFor={id} className="text-sm font-semibold">
        {label}
      </label>
      <select
        id={id}
        value={value}
        className={CONTROL}
        onChange={(event) => {
          onChange(event.target.value);
        }}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.name}
          </option>
        ))}
      </select>
    </div>
  );
}
