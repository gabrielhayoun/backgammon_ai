import { useEffect, useRef, useState } from "react";

import type { CommentaryLine, Seats } from "../match";
import {
  ANNOUNCEMENT_GAP_MS,
  newestSeq,
  pendingLines,
  waitBefore,
} from "./announcement";
import { announcementText } from "./commentary-text";

/**
 * The text a live region should hold, throttled (BG-69, Q008): the lines that arrive
 * after the hook mounted are spoken at most once every `gapMs`; those that wait are
 * summed up in one announcement. Lines present at the start (a page opened mid-match) are
 * history: listed elsewhere, never announced. The timer is the one external system the
 * effect synchronises with (TY714); the text it sets is state, since only the hook knows
 * what it has already said.
 *
 * @param lines - The lines held, in `seq` order.
 * @param seats - Who plays each side, for the names.
 * @param gapMs - The least time between two announcements.
 * @returns What the region holds now: empty until something is announced.
 */
export function useThrottledAnnouncement(
  lines: readonly CommentaryLine[],
  seats: Seats,
  gapMs: number = ANNOUNCEMENT_GAP_MS,
): string {
  const [spoken, setSpoken] = useState({ through: newestSeq(lines), text: "" });
  const lastSpokenAt = useRef<number | null>(null);

  useEffect(() => {
    const pending = pendingLines(lines, spoken.through);
    if (pending.length === 0) {
      return;
    }
    const timer = setTimeout(
      () => {
        lastSpokenAt.current = performance.now();
        setSpoken({
          through: newestSeq(pending),
          text: announcementText(pending, seats),
        });
      },
      waitBefore(lastSpokenAt.current, performance.now(), gapMs),
    );
    return () => {
      clearTimeout(timer);
    };
  }, [lines, seats, spoken.through, gapMs]);

  return spoken.text;
}
