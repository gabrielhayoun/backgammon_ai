import { Fragment, type ReactNode, useId } from "react";

import { CONTROL, MUTED } from "./styles";

/** Props of {@link ChoiceRow}. */
export interface ChoiceRowProps {
  /** The radio group's `name`: the rows of one group share it. */
  readonly group: string;
  readonly value: string;
  readonly selected: boolean;
  readonly disabled?: boolean;
  /** The radio's name, which a screen reader says first. */
  readonly title: string;
  /** What describes the choice: its summary, its rating. Read after the name. */
  readonly notes: readonly string[];
  readonly onSelect: () => void;
  /** What follows the row, such as the levels of the choice, while it is selected. */
  readonly children?: ReactNode;
}

/**
 * One choice of a radio group: a native radio inside its label, so the whole block is the
 * click target. The radio is named by the title alone (`aria-labelledby`) and described
 * by the notes (`aria-describedby`), so a screen reader says "Random, radio button, 1 of
 * 7" and then its summary, not the whole paragraph as its name.
 */
export function ChoiceRow({
  group,
  value,
  selected,
  disabled = false,
  title,
  notes,
  onSelect,
  children,
}: ChoiceRowProps) {
  const id = useId();
  const titleId = `${id}-title`;
  const notesId = `${id}-notes`;
  return (
    <div className="grid gap-2">
      <label
        className={`flex items-start gap-3 rounded-lg border px-3 py-2 ${
          selected ? "border-ui-accent" : "border-ui-border"
        }`}
      >
        <input
          type="radio"
          name={group}
          value={value}
          checked={selected}
          disabled={disabled}
          aria-labelledby={titleId}
          aria-describedby={notes.length === 0 ? undefined : notesId}
          className={`mt-1 ${CONTROL}`}
          onChange={onSelect}
        />
        <span className="grid gap-0.5">
          <span
            id={titleId}
            className={disabled ? "text-ui-text-muted" : "font-semibold"}
          >
            {title}
          </span>
          {notes.length === 0 ? null : (
            <span id={notesId} className={`grid gap-0.5 ${MUTED}`}>
              {notes.map((note, index) => (
                // The space between notes is what a screen reader reads between them.
                <Fragment key={note}>
                  {index === 0 ? null : " "}
                  <span>{note}</span>
                </Fragment>
              ))}
            </span>
          )}
        </span>
      </label>
      {children}
    </div>
  );
}
