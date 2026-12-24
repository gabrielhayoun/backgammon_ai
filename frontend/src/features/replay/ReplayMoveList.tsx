import { useEffect, useRef } from "react";

import type { ReplayFrame } from "../../shared/match";
import { describeEvent } from "../../shared/match-ui";
import { scrollOffset } from "./replay-view";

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
 * `aria-current="step"` (and drawn in the accent colour, bold). The list scrolls inside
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
          </button>
        </li>
      ))}
    </ol>
  );
}
