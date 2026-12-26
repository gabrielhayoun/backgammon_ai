import { noticesOf, type CommentaryLine } from "../match";
import { noticeText } from "./commentary-text";

/** Props of {@link BotNotices}. */
export interface BotNoticesProps {
  /** The lines held; the notices among them are the ones said. */
  readonly lines: readonly CommentaryLine[];
}

/**
 * The seats that fell back to the heuristic bot, in words, under the connection's status
 * (BG-69, Q010): the latest notice of each seat, in the server's own sentence (it names
 * the bot and who plays now) after the seat's colour. A plain list, not a live region:
 * the commentary's live region announces the line once. Nothing is drawn when no seat
 * fell back.
 */
export function BotNotices({ lines }: BotNoticesProps) {
  const notices = noticesOf(lines);
  if (notices.length === 0) {
    return null;
  }
  return (
    <ul
      aria-label="Bot notices"
      className="grid gap-1 border-l-4 border-ui-accent pl-3 [overflow-wrap:anywhere]"
    >
      {notices.map((notice) => (
        <li key={notice.side}>{noticeText(notice)}</li>
      ))}
    </ul>
  );
}
