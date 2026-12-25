import { type RefObject, useEffect, useEffectEvent } from "react";

import { indexOfPointer } from "./chart-view";

/**
 * Listens to the clicks on the chart (TY714: a subscription to the browser) and hands the
 * index of the frame each one means to `onIndex` (spec Q006). It is a pointer shortcut to
 * what the scrubber, the buttons and the keys already do, so the SVG is no control: it has
 * no role, no tab stop and no key handling of its own (TZ422).
 *
 * @param element - The chart's SVG; it must be mounted.
 * @param count - How many frames the replay has.
 * @param onIndex - Moves the viewer to the frame at this index.
 */
export function useChartSeek(
  element: RefObject<SVGSVGElement | null>,
  count: number,
  onIndex: (index: number) => void,
): void {
  const handle = useEffectEvent((event: MouseEvent) => {
    const bounds = element.current?.getBoundingClientRect();
    const index =
      bounds === undefined
        ? null
        : indexOfPointer(event.clientX, bounds.left, bounds.width, count);
    if (index !== null) {
      onIndex(index);
    }
  });
  useEffect(() => {
    const target = element.current;
    if (target === null) {
      return undefined;
    }
    const listener = (event: MouseEvent) => {
      handle(event);
    };
    target.addEventListener("click", listener);
    return () => {
      target.removeEventListener("click", listener);
    };
  }, [element]);
}
