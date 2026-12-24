import { useId } from "react";

import type { FieldText } from "../../domain/theme";
import { FOCUS } from "./styles";

/** Props of {@link ColorField}. */
export interface ColorFieldProps {
  /** The colour's name, such as `White checker fill`; it names the hex field. */
  readonly label: string;
  /** The colour the theme holds now, as `#rrggbb`. */
  readonly value: string;
  /** What the player typed in the hex field and why it is refused, if they edited it. */
  readonly field: FieldText | undefined;
  readonly onChange: (text: string) => void;
}

/**
 * One colour of the theme: a hex field, which carries the logic, and the browser's
 * colour picker beside it. Both are named (TY722); a text that is not a colour is shown
 * as typed with the message below it, naming the field, while the picker, like the
 * theme, keeps the last valid colour.
 */
export function ColorField({ label, value, field, onChange }: ColorFieldProps) {
  const id = useId();
  const errorId = useId();
  const message = field?.message ?? null;
  return (
    <div className="grid gap-1">
      <label htmlFor={id} className="text-sm font-semibold">
        {label}
      </label>
      <div className="flex items-center gap-2">
        <input
          id={id}
          type="text"
          autoComplete="off"
          spellCheck={false}
          value={field?.text ?? value}
          aria-invalid={message !== null}
          aria-describedby={message === null ? undefined : errorId}
          className={`w-28 rounded-md border border-ui-border bg-ui-surface px-2 py-1 font-mono ${FOCUS}`}
          onChange={(event) => {
            onChange(event.target.value);
          }}
        />
        <input
          type="color"
          aria-label={`${label}, colour picker`}
          value={value}
          className={`h-8 w-10 cursor-pointer rounded-md border border-ui-border bg-ui-surface ${FOCUS}`}
          onChange={(event) => {
            onChange(event.target.value);
          }}
        />
      </div>
      {message === null ? null : (
        <p id={errorId} className="text-sm font-semibold">
          {label}: {message}
        </p>
      )}
    </div>
  );
}
