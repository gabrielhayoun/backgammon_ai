import { useId, useRef } from "react";

import {
  BoardGeometry,
  type BoardTarget,
  type BoardView,
  type HomeSide,
  type Side,
} from "../../domain/board";
import type { BoardInput } from "./board-input";
import { BOARD_INPUT_HINT, BOARD_KEYBOARD_HINT } from "./board-keyboard";
import { DEFAULT_BOARD_LABEL } from "./board-labels";
import type { BoardMotion } from "./board-motion";
import { BoardDrawing } from "./BoardDrawing";
import { BoardOverlay } from "./BoardOverlay";
import { useBoardDrag } from "./use-board-drag";
import { useBoardMotion } from "./use-board-motion";

export type { BoardInput } from "./board-input";
export type { BoardMotion } from "./board-motion";

/** Props of {@link Board}. */
export interface BoardProps {
  /** What to show: the checkers, the dice and the cube. A `BoardFixture` is one. */
  readonly view: BoardView;
  /** Whose side is drawn at the bottom; points are numbered from that side. */
  readonly viewer: Side;
  /** Where the viewer's home board and tray are; on the right when left out. */
  readonly homeSide?: HomeSide;
  /**
   * Targets to outline and name as highlighted, such as the legal destinations of a
   * selected checker (BG-27). None when left out.
   */
  readonly highlights?: readonly BoardTarget[];
  /** The board's accessible name; `Backgammon board` when left out. */
  readonly label?: string;
  /** Presses and drags (BG-27); the board is read-only when left out. */
  readonly input?: BoardInput;
  /** A movement to play once over the state drawn (BG-28); none when left out. */
  readonly motion?: BoardMotion | null;
}

const NO_HIGHLIGHTS: readonly BoardTarget[] = Object.freeze([]);

/**
 * The backgammon board (ADR-007): an SVG drawing of any position, under an HTML overlay
 * of 27 buttons (the points, the bar and the trays) that gives the board its roles,
 * names, focus and input. Both layers follow one `BoardGeometry`, with the viewer at the
 * bottom. The board fills its container's width and keeps its proportions, so a 390 px
 * wide board has points 24 px wide. It shows what it is given and holds no rules
 * (ADR-003): with `input`, it reports presses and drags, and draws a dragged checker
 * under the pointer. Render it inside a `ThemeProvider`: every colour comes from the
 * theme's tokens (ADR-008).
 */
export function Board({
  view,
  viewer,
  homeSide = "right",
  highlights = NO_HIGHLIGHTS,
  label = DEFAULT_BOARD_LABEL,
  input,
  motion = null,
}: BoardProps) {
  const hintId = useId();
  const element = useRef<HTMLDivElement>(null);
  // One geometry in checker diameters drives both layers: it is the drawing's viewBox,
  // and the overlay places its elements in percentages of it.
  const geometry = new BoardGeometry(1, { viewer, homeSide });
  const { floating, handlersOf } = useBoardDrag(geometry, element, input);
  useBoardMotion(element, geometry, view, motion);
  return (
    <div
      ref={element}
      role="group"
      aria-label={label}
      aria-describedby={hintId}
      className="relative w-full select-none"
      style={{ aspectRatio: `${String(geometry.width)} / ${String(geometry.height)}` }}
    >
      <BoardDrawing
        geometry={geometry}
        view={view}
        highlights={highlights}
        selected={input?.selected ?? null}
        floating={input === undefined ? null : floating}
      />
      <BoardOverlay
        geometry={geometry}
        view={view}
        highlights={highlights}
        input={input}
        handlersOf={handlersOf}
      />
      <p id={hintId} hidden>
        {input === undefined
          ? BOARD_KEYBOARD_HINT
          : `${BOARD_KEYBOARD_HINT} ${BOARD_INPUT_HINT}`}
      </p>
    </div>
  );
}
