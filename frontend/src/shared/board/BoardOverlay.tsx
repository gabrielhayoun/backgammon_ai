import { type KeyboardEvent, useId, useState } from "react";

import {
  BOARD_TARGETS,
  type BoardGeometry,
  type BoardTarget,
  type BoardTargetKey,
  type BoardView,
  type FocusCursor,
  focusCursorAt,
  moveFocus,
  targetCounts,
  targetKey,
  targetRect,
  toPointNumber,
} from "../../domain/board";
import { BOARD_COLORS } from "./board-colors";
import { cubeRect, diceBounds, percentBox } from "./board-drawing";
import { focusMoveOfKey } from "./board-keyboard";
import {
  describeCube,
  describeDice,
  describeTarget,
  markHighlighted,
  markInput,
} from "./board-labels";
import type { BoardInput } from "./board-input";
import type { TargetHandlers } from "./use-board-drag";

/** Props of {@link BoardOverlay}. */
export interface BoardOverlayProps {
  /** The layout of the drawing underneath; the overlay places itself with the same one. */
  readonly geometry: BoardGeometry;
  readonly view: BoardView;
  readonly highlights: readonly BoardTarget[];
  /** The board's input; the buttons do nothing without it. */
  readonly input: BoardInput | undefined;
  /** The press and drag handlers of a target (`useBoardDrag`). */
  readonly handlersOf: (target: BoardTarget) => TargetHandlers;
}

/** The tab stop when the board is first entered. */
const FIRST_TARGET: BoardTarget = Object.freeze({
  kind: "point",
  point: toPointNumber(1),
});

// The focus outline covers the outer 3 px of the target, and the band beneath it the
// next 2 px, both inside the target so that neighbouring targets never hide them.
const BUTTON_CLASSES = [
  "absolute rounded-sm",
  "focus-visible:outline-3 focus-visible:-outline-offset-3",
  "focus-visible:ring-5 focus-visible:ring-inset",
  BOARD_COLORS.focusRing,
  BOARD_COLORS.focusBand,
].join(" ");

/**
 * Lays the board's accessible layer over the drawing (ADR-007): a named image for the
 * dice and one for the cube, then one native button per target, in numeric order, each
 * placed exactly over its target and named after what it holds. The 27 buttons are one
 * tab stop; arrow keys, Home and End move the focus as the board is laid out, and the
 * focused button becomes the tab stop. With an input (BG-27), the buttons report presses
 * and drags, and their names say which checker is picked up and which can move; the
 * movable ones take touch drags instead of scrolling the page.
 */
export function BoardOverlay({
  geometry,
  view,
  highlights,
  input,
  handlersOf,
}: BoardOverlayProps) {
  const idPrefix = useId();
  const [tabStop, setTabStop] = useState<FocusCursor>(() =>
    focusCursorAt(geometry, FIRST_TARGET),
  );
  const viewer = geometry.orientation.viewer;
  const highlighted = new Set(highlights.map(targetKey));
  const movable = new Set(input?.movable.map(targetKey));
  const selectedTarget = input?.selected ?? null;
  const selected = selectedTarget === null ? null : targetKey(selectedTarget);
  const inputState = (key: BoardTargetKey) => {
    if (key === selected) {
      return "selected";
    }
    return movable.has(key) ? "movable" : "none";
  };
  const buttonId = (target: BoardTarget) => `${idPrefix}${targetKey(target)}`;

  function handleKeyDown(target: BoardTarget, event: KeyboardEvent<HTMLButtonElement>) {
    const move = focusMoveOfKey(event.key);
    if (move === undefined) {
      return;
    }
    event.preventDefault();
    // The focused button is the tab stop; its row tells which row the bar is in.
    const from = focusCursorAt(geometry, target, tabStop.row);
    const next = moveFocus(geometry, from, move);
    setTabStop(next);
    event.currentTarget.ownerDocument.getElementById(buttonId(next.target))?.focus();
  }

  function handleFocus(target: BoardTarget) {
    // Keep the cursor when its target is focused again, so the bar keeps its row.
    setTabStop((current) =>
      targetKey(current.target) === targetKey(target)
        ? current
        : focusCursorAt(geometry, target),
    );
  }

  return (
    <>
      {view.dice.kind === "rolled" && (
        <div
          role="img"
          aria-label={describeDice(view.dice)}
          className="absolute"
          style={percentBox(
            geometry,
            diceBounds(geometry.diceAnchor(view.dice.roller), geometry.unit),
          )}
        />
      )}
      <div
        role="img"
        aria-label={describeCube(view.cube)}
        className="absolute"
        style={percentBox(
          geometry,
          cubeRect(geometry.cubeAnchor(view.cube.owner), geometry.unit),
        )}
      />
      {BOARD_TARGETS.map((target) => {
        const key = targetKey(target);
        const state = inputState(key);
        const name = markInput(
          describeTarget(target, targetCounts(view.position, viewer, target)),
          state,
        );
        return (
          <button
            key={key}
            id={buttonId(target)}
            type="button"
            tabIndex={key === targetKey(tabStop.target) ? 0 : -1}
            aria-label={highlighted.has(key) ? markHighlighted(name) : name}
            className={
              state === "none"
                ? BUTTON_CLASSES
                : `${BUTTON_CLASSES} cursor-grab touch-none`
            }
            style={percentBox(geometry, targetRect(geometry, target))}
            onFocus={() => {
              handleFocus(target);
            }}
            onKeyDown={(event) => {
              handleKeyDown(target, event);
            }}
            {...(input === undefined ? {} : handlersOf(target))}
          />
        );
      })}
    </>
  );
}
