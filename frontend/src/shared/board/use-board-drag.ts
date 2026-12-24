import { type PointerEvent, type RefObject, useRef, useState } from "react";

import {
  type BoardGeometry,
  type BoardTarget,
  type Side,
  targetKey,
  type Vec2,
} from "../../domain/board";
import type { BoardInput } from "./board-input";
import { boardPointOf, isDragDistance, targetAt } from "./board-pointer";

/** A checker following the pointer: where it was lifted from, and where it is now. */
export interface FloatingChecker {
  readonly side: Side;
  readonly target: BoardTarget;
  /** In the geometry's units; `null` until the board has a size. */
  readonly at: Vec2 | null;
}

/** The handlers of one overlay button. */
export interface TargetHandlers {
  readonly onClick: () => void;
  readonly onPointerDown: (event: PointerEvent<HTMLButtonElement>) => void;
  readonly onPointerMove: (event: PointerEvent<HTMLButtonElement>) => void;
  readonly onPointerUp: (event: PointerEvent<HTMLButtonElement>) => void;
  readonly onPointerCancel: (event: PointerEvent<HTMLButtonElement>) => void;
}

interface Pointer {
  readonly id: number;
  readonly target: BoardTarget;
  readonly start: Vec2;
  readonly dragging: boolean;
}

/**
 * Turns the overlay's pointer events into presses and drags (ADR-007): a press is a
 * click (or Enter or Space, which click a button); a drag starts when a pointer that went
 * down on a movable target moves 5 pixels, follows it with the lifted checker, and ends
 * over the target under it, or nowhere when cancelled. The board owns the pointer; what
 * a press or a drop means is the caller's (BG-27, spec Q006).
 *
 * @param geometry - The board's layout, for the target under the pointer.
 * @param board - The board's element, whose rectangle scales the pointer.
 * @param input - The caller's input, or `undefined` for a read-only board.
 * @returns The checker following the pointer, if any, and the handlers of a target.
 */
export function useBoardDrag(
  geometry: BoardGeometry,
  board: RefObject<HTMLDivElement | null>,
  input: BoardInput | undefined,
): {
  readonly floating: FloatingChecker | null;
  readonly handlersOf: (target: BoardTarget) => TargetHandlers;
} {
  const pointer = useRef<Pointer | null>(null);
  // Browsers click the button that captured the pointer after a drag: one to swallow.
  const swallowClick = useRef(false);
  const [floating, setFloating] = useState<FloatingChecker | null>(null);

  function pointOf(event: PointerEvent<HTMLButtonElement>): Vec2 | null {
    const element = board.current;
    return element === null
      ? null
      : boardPointOf(
          event.clientX,
          event.clientY,
          element.getBoundingClientRect(),
          geometry,
        );
  }

  function end(target: BoardTarget | null): void {
    const current = pointer.current;
    pointer.current = null;
    if (current?.dragging === true) {
      swallowClick.current = true;
      setFloating(null);
      input?.onDragEnd(target);
    }
  }

  function handlersOf(target: BoardTarget): TargetHandlers {
    const key = targetKey(target);
    const movable = input?.movable.some((other) => targetKey(other) === key) === true;
    return {
      onClick: () => {
        if (swallowClick.current) {
          swallowClick.current = false;
          return;
        }
        input?.onPress(target);
      },
      onPointerDown: (event) => {
        swallowClick.current = false;
        if (!movable || (event.pointerType === "mouse" && event.button !== 0)) {
          return;
        }
        event.currentTarget.setPointerCapture(event.pointerId);
        pointer.current = {
          id: event.pointerId,
          target,
          start: { x: event.clientX, y: event.clientY },
          dragging: false,
        };
      },
      onPointerMove: (event) => {
        const current = pointer.current;
        if (current?.id !== event.pointerId || input === undefined) {
          return;
        }
        if (!current.dragging) {
          if (!isDragDistance(current.start, { x: event.clientX, y: event.clientY })) {
            return;
          }
          pointer.current = { ...current, dragging: true };
          input.onDragStart(current.target);
        }
        setFloating({ side: input.side, target: current.target, at: pointOf(event) });
      },
      onPointerUp: (event) => {
        if (pointer.current?.id === event.pointerId) {
          end(targetAt(geometry, pointOf(event)));
        }
      },
      onPointerCancel: (event) => {
        if (pointer.current?.id === event.pointerId) {
          end(null);
        }
      },
    };
  }

  return { floating, handlersOf };
}
