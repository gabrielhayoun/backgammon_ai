import { type Ref, useId, useState } from "react";

import { OUTLINED_BUTTON } from "../../shared/match-ui";

/** Props of {@link NotationForm}. */
export interface NotationFormProps {
  /** Plays typed moves; returns why they were refused, or `null` once played. */
  readonly onPlay: (text: string) => string | null;
  /** While a command answers the decision. */
  readonly disabled: boolean;
  /** The text field, for the shortcut that focuses it. */
  readonly inputRef?: Ref<HTMLInputElement>;
}

/**
 * Typed notation (BG-27, spec Q008): moves such as `13/7 8/7`, resolved against the
 * legal-move graph by the room; a refusal is shown under the field and announced.
 */
export function NotationForm({ onPlay, disabled, inputRef }: NotationFormProps) {
  const id = useId();
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const errorId = `${id}-error`;
  return (
    <form
      className="grid gap-1"
      onSubmit={(event) => {
        event.preventDefault();
        const refusal = onPlay(text);
        setError(refusal);
        if (refusal === null) {
          setText("");
        }
      }}
    >
      <label htmlFor={`${id}-moves`} className="font-semibold">
        Type moves
      </label>
      <div className="flex flex-wrap gap-2">
        <input
          id={`${id}-moves`}
          ref={inputRef}
          type="text"
          value={text}
          disabled={disabled}
          autoComplete="off"
          spellCheck={false}
          placeholder="13/7 8/7"
          aria-invalid={error !== null}
          aria-describedby={error === null ? undefined : errorId}
          className="min-w-0 flex-1 rounded-md border border-ui-border bg-ui-surface px-3 py-1 text-ui-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus"
          onChange={(event) => {
            setText(event.target.value);
          }}
        />
        <button type="submit" className={OUTLINED_BUTTON} disabled={disabled}>
          Play
        </button>
      </div>
      {error === null ? null : (
        <p id={errorId} role="alert" className="text-sm font-semibold">
          {error}
        </p>
      )}
    </form>
  );
}
