import type { CommentarySpeaker, ReplayFrame, Seats } from "../../shared/match";
import { CommentaryLineItem, PANEL, silentNote } from "../../shared/match-ui";

/** Props of {@link ReplayCommentary}. */
export interface ReplayCommentaryProps {
  /** The frame shown. */
  readonly frame: ReplayFrame;
  readonly seats: Seats;
  /** The seats held by bots, and how each talks. */
  readonly speakers: readonly CommentarySpeaker[];
}

/**
 * What the bots said with the event shown (BG-69, spec Q011), in step with the scrubber,
 * the keys and the chart: the lines of the frame, or a sentence that none was said, and a
 * note for each bot that does not comment. The lines are in a polite live region, so a
 * screen reader hears them as the guest moves to a frame that has some; the sentence about
 * silence is outside it, so that stepping over plain events says nothing. Nothing is
 * drawn when no bot plays (a replay of hot-seat). The text is a text node, never markup
 * (TZ103).
 */
export function ReplayCommentary({ frame, seats, speakers }: ReplayCommentaryProps) {
  if (speakers.length === 0) {
    return null;
  }
  const silent = silentNote(speakers);
  const allSilent = speakers.every((speaker) => speaker.talk === "none");
  const lines = frame.commentary;
  return (
    <section aria-label="Commentary" className={PANEL}>
      <h2 className="text-xl font-bold">Commentary</h2>
      {silent === null ? null : <p className="text-ui-text-muted">{silent}</p>}
      <div aria-live="polite" aria-atomic="true" className="grid gap-2">
        {lines.length === 0 ? null : (
          <ol aria-label="Said with this event" className="grid gap-2">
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
      {lines.length === 0 && !allSilent ? (
        <p className="text-ui-text-muted">Nothing was said with this event.</p>
      ) : null}
    </section>
  );
}
