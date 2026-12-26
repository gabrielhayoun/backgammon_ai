import type { CommentaryLine, CommentarySpeaker, Seats } from "../match";
import { CommentaryLineItem } from "./CommentaryLineItem";
import { emptyText, silentNote } from "./commentary-text";
import { useKeepEndInView } from "./use-keep-end-in-view";

/** Props of {@link CommentaryPanel}. */
export interface CommentaryPanelProps {
  /** The tab panel's id, which its tab names in `aria-controls`. */
  readonly id: string;
  /** The id of the tab that labels this panel. */
  readonly labelledBy: string;
  /** What the bots said, in event order. */
  readonly lines: readonly CommentaryLine[];
  readonly seats: Seats;
  /** The seats held by bots, and how each talks. */
  readonly speakers: readonly CommentarySpeaker[];
}

/**
 * The commentary tab's panel (BG-69): a note for each bot that does not comment, what to
 * expect before the first line, and the lines in event order with the newest kept in
 * view. The panel is a focusable scroll region, so the keyboard can scroll it (the
 * WAI-ARIA tabs pattern; axe's `scrollable-region-focusable`), and it only shows: what
 * was said and when is the server's (ADR-003).
 */
export function CommentaryPanel({
  id,
  labelledBy,
  lines,
  seats,
  speakers,
}: CommentaryPanelProps) {
  const { ref, onScroll } = useKeepEndInView<HTMLDivElement>(lines.length);
  const silent = silentNote(speakers);
  const empty = lines.length === 0 ? emptyText(speakers) : null;
  return (
    <div
      ref={ref}
      id={id}
      role="tabpanel"
      aria-labelledby={labelledBy}
      // A panel without controls takes the focus, so the keyboard can scroll it.
      // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
      tabIndex={0}
      className="grid max-h-64 gap-2 overflow-y-auto rounded-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus"
      onScroll={onScroll}
    >
      {silent === null ? null : <p className="text-ui-text-muted">{silent}</p>}
      {empty === null ? null : <p className="text-ui-text-muted">{empty}</p>}
      {lines.length === 0 ? null : (
        <ol aria-label="Commentary" className="grid gap-2">
          {lines.map((line) => (
            <CommentaryLineItem
              key={`${String(line.seq)}-${line.author}-${line.kind}`}
              line={line}
              seats={seats}
            />
          ))}
        </ol>
      )}
    </div>
  );
}
