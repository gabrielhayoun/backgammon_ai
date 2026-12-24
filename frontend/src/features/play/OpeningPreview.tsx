import { countPips } from "../../domain/board";
import { Board, OPENING_VIEW } from "../../shared/board";

const PIP_COUNTS = `Pip counts: White ${String(countPips(OPENING_VIEW.position, "white"))}, Black ${String(countPips(OPENING_VIEW.position, "black"))}`;

/** The board in the opening position, as the home page showed it in M1. */
export function OpeningPreview() {
  return (
    <figure className="grid content-start gap-2">
      <Board
        view={OPENING_VIEW}
        viewer="white"
        label="The board, set up for a new game"
      />
      <figcaption className="mx-4 rounded-xl border border-ui-border bg-ui-surface px-4 py-2 sm:mx-0">
        {PIP_COUNTS}
      </figcaption>
    </figure>
  );
}
