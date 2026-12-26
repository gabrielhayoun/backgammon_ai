import type { CommentaryLine, Seats } from "../match";
import { useThrottledAnnouncement } from "./use-throttled-announcement";

/** Props of {@link CommentaryAnnouncer}. */
export interface CommentaryAnnouncerProps {
  readonly lines: readonly CommentaryLine[];
  readonly seats: Seats;
  /** Whether new lines are announced: the guest's preference. */
  readonly enabled: boolean;
}

interface SpeakerProps {
  readonly lines: readonly CommentaryLine[];
  readonly seats: Seats;
}

function Speaker({ lines, seats }: SpeakerProps) {
  const text = useThrottledAnnouncement(lines, seats);
  return text === "" ? null : <p>{text}</p>;
}

/**
 * The live region that announces new commentary (BG-69, TY723): polite, so it waits for
 * the screen reader to finish, and atomic, so it reads the whole announcement. It is
 * visually hidden and always in the page, so that a screen reader has it before the first
 * line; what it holds is throttled (`useThrottledAnnouncement`). Turned off, it is empty,
 * and turning it on again starts from the lines then present, so that nothing old is read
 * out. The tabs own it, not a panel, so that a guest on another tab still hears it.
 */
export function CommentaryAnnouncer({
  lines,
  seats,
  enabled,
}: CommentaryAnnouncerProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      aria-atomic="true"
      aria-label="Commentary announcements"
      className="sr-only"
    >
      {enabled ? <Speaker lines={lines} seats={seats} /> : null}
    </div>
  );
}
