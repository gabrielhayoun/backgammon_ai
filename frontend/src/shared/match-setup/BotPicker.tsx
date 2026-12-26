import type { ReactNode } from "react";

import type { BotCatalogue, Difficulty } from "../match";
import { ratingsNote } from "./bot-text";
import { BotOption } from "./BotOption";
import { FIELDSET, LEGEND, MUTED, CONTROL } from "./styles";

/** What the picker shows of the catalogue: loading, failed, or the list. */
export type CatalogueView =
  | { readonly status: "loading" }
  | {
      readonly status: "failed";
      /** What went wrong, in words. */
      readonly message: string;
      readonly onRetry: () => void;
    }
  | { readonly status: "ready"; readonly catalogue: BotCatalogue };

/** Props of {@link BotPicker}. */
export interface BotPickerProps {
  /** The group's visible name. */
  readonly legend: string;
  /** The radio group's `name`, which its choices share. */
  readonly group: string;
  readonly view: CatalogueView;
  /** The bot selected, or `null` when none is, or when `extra` holds the selection. */
  readonly selectedId: string | null;
  /** The level in force for the selected bot. */
  readonly difficulty: Difficulty | null;
  readonly onSelect: (id: string) => void;
  readonly onDifficulty: (difficulty: Difficulty) => void;
  /**
   * Whether the list ends with the ratings' caption; `true` when left out. A page with
   * several pickers says it once itself, with `ratingsNote`.
   */
  readonly showRatingsNote?: boolean;
  /**
   * More choices of the same group, after a separator and apart from the ladder: the new
   * game's hot-seat. They must use the same `group`.
   */
  readonly extra?: ReactNode;
}

/**
 * How many rows the skeleton shows: about as many as the catalogue lists (the ladder's
 * bots and the models, available or not), and about as tall as a row of the list, so that
 * what sits below the picker does not jump when the list arrives (BG-77: a layout shift of
 * 0.18 on a phone, with three short rows).
 */
const SKELETON_ROWS = Array.from({ length: 7 }, (_, row) => row);

function Loading() {
  return (
    <div role="status" className="grid gap-2">
      <span className="sr-only">Loading the opponents…</span>
      {SKELETON_ROWS.map((row) => (
        <div
          key={row}
          aria-hidden
          className="h-40 animate-pulse rounded-lg bg-ui-border motion-reduce:animate-none sm:h-32"
        />
      ))}
    </div>
  );
}

interface FailedProps {
  readonly message: string;
  readonly onRetry: () => void;
}

function Failed({ message, onRetry }: FailedProps) {
  return (
    <div
      role="alert"
      className="grid gap-2 rounded-lg border border-ui-accent px-3 py-2"
    >
      <p className="font-semibold">The list of opponents could not be loaded.</p>
      <p>{message}</p>
      <button
        type="button"
        onClick={onRetry}
        className={`justify-self-start rounded-md border border-ui-accent bg-ui-surface px-3 py-1 text-ui-text ${CONTROL}`}
      >
        Try again
      </button>
    </div>
  );
}

/**
 * The bot picker (BG-68): a labelled radio group of the bots the catalogue lists, in the
 * server's order, with a skeleton while it loads and an error with "Try again" when it
 * fails. It lists what it is told and decides nothing: which bots exist, their order,
 * their levels and whether they are available are the catalogue's. It knows no mutation
 * and no hot-seat (`extra` takes it), so the arena's pages can render pickers of their own.
 */
export function BotPicker({
  legend,
  group,
  view,
  selectedId,
  difficulty,
  onSelect,
  onDifficulty,
  showRatingsNote = true,
  extra,
}: BotPickerProps) {
  const rated =
    view.status === "ready" && view.catalogue.bots.some((bot) => bot.rating !== null);
  return (
    <fieldset aria-busy={view.status === "loading"} className={FIELDSET}>
      <legend className={LEGEND}>{legend}</legend>
      {view.status === "loading" ? <Loading /> : null}
      {view.status === "failed" ? (
        <Failed message={view.message} onRetry={view.onRetry} />
      ) : null}
      {view.status === "ready" ? (
        <div className="grid gap-2">
          {view.catalogue.bots.map((bot) => (
            <BotOption
              key={bot.id}
              bot={bot}
              group={group}
              selected={bot.id === selectedId}
              difficulty={difficulty}
              onSelect={onSelect}
              onDifficulty={onDifficulty}
            />
          ))}
          {showRatingsNote && rated && view.catalogue.run !== null ? (
            <p className={MUTED}>{ratingsNote(view.catalogue.run)}</p>
          ) : null}
        </div>
      ) : null}
      {extra === undefined ? null : (
        <div className="grid gap-2 border-t border-ui-border pt-2">{extra}</div>
      )}
    </fieldset>
  );
}
