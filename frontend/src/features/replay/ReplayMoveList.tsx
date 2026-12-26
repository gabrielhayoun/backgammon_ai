import { useEffect, useRef } from "react";

import type { ReplayFrame } from "../../shared/match";
import { describeEvent } from "../../shared/match-ui";
import { scrollOffset } from "./replay-view";

/**
 * The mark of an event a bot said something with (BG-69): a speech bubble for the eye,
 * and "with commentary" for a screen reader, which reads it after the event.
 */
function CommentaryMark() {
  return (
    <>
      <svg
        aria-hidden="true"
        viewBox="0 0 16 16"
        className="ml-2 inline-block size-4 align-text-bottom"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinejoin="round"
      >
        <path d="M2.5 3h11a1 1 0 0 1 1 1v6.5a1 1 0 0 1-1 1H8l-3 2.5v-2.5H2.5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z" />
      </svg>
      <span className="sr-only">, with commentary</span>
    </>
  );
}

/** Props of {@link ReplayMoveList}. */
export interface ReplayMoveListProps {
  readonly frames: readonly ReplayFrame[];
  /** The index of the frame shown. */
  readonly index: number;
  /** An event was pressed: the viewer jumps to the frame with this `seq`. */
  readonly onSelect: (frame: number) => void;
}

/**
 * The match's events in words, in step with the viewer (BG-45): an ordered list in which
 * each event is a button that jumps to it, and the current one is marked with
 * `aria-current="step"` (and drawn in the accent colour, bold); an event a bot said
 * something with carries a speech-bubble mark (BG-69). The list scrolls inside
 * itself to keep the current event in view, by setting its own scroll offset, never the
 * page's and never smoothly.
 */
export function ReplayMoveList({ frames, index, onSelect }: ReplayMoveListProps) {
  const list = useRef<HTMLOListElement>(null);

  useEffect(() => {
    const element = list.current;
    if (element === null) {
      return;
    }
    const current = element.querySelector<HTMLElement>('[aria-current="step"]');
    if (current !== null) {
      element.scrollTop = scrollOffset(
        current.offsetTop,
        current.offsetHeight,
        element.scrollTop,
        element.clientHeight,
      );
    }
  }, [index]);

  return (
    <ol
      ref={list}
      aria-label="Events"
      className="relative grid max-h-64 gap-0.5 overflow-y-auto rounded-md border border-ui-border p-1"
    >
      {frames.map((frame, position) => (
        <li key={frame.seq}>
          <button
            type="button"
            aria-current={position === index ? "step" : undefined}
            className={`w-full rounded-md px-2 py-0.5 text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus ${position === index ? "bg-ui-accent font-semibold text-ui-on-accent" : "text-ui-text"}`}
            onClick={() => {
              onSelect(frame.seq);
            }}
          >
            {`${String(frame.seq)}. ${describeEvent(frame.event)}`}
            {frame.commentary.length === 0 ? null : <CommentaryMark />}
          </button>
        </li>
      ))}
    </ol>
  );
}
