import { useEffect, useRef } from "react";

/** How near the end counts as at the end, in pixels. */
const NEAR_END_PX = 24;

/**
 * Keeps the end of a scrolling list in view as it grows (BG-69, Q007): when the count
 * of its items changes, the element's own scroll offset moves to the end, but only while
 * the reader is at the end (a reader who scrolled up to read is not pulled back). It sets
 * `scrollTop`, an instant move: it never animates, so reduced motion needs no case, and
 * it never calls `focus()` or `scrollIntoView`, so it cannot take the focus or move the
 * page. The effect synchronises with the DOM's scroll position (TY714).
 *
 * @param count - How many items the list holds.
 * @returns The ref and the scroll handler for the scrolling element.
 */
export function useKeepEndInView<T extends HTMLElement>(count: number) {
  const ref = useRef<T>(null);
  const atEnd = useRef(true);

  useEffect(() => {
    const element = ref.current;
    if (element !== null && atEnd.current) {
      element.scrollTop = element.scrollHeight;
    }
  }, [count]);

  const onScroll = (): void => {
    const element = ref.current;
    if (element !== null) {
      atEnd.current =
        element.scrollHeight - element.scrollTop - element.clientHeight <= NEAR_END_PX;
    }
  };
  return { ref, onScroll };
}
