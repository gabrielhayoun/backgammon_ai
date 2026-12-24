import type { Side } from "../../domain/board";
import { CHECKER_COLORS } from "./board-colors";
import { DRAWING } from "./board-drawing";

/** Props of {@link CheckerSwatch}. */
export interface CheckerSwatchProps {
  readonly side: Side;
}

/**
 * A small checker in a side's theme colours, beside a player's name (BG-27). Decorative:
 * the side is always named in text too.
 */
export function CheckerSwatch({ side }: CheckerSwatchProps) {
  const colors = CHECKER_COLORS[side];
  return (
    <svg
      aria-hidden="true"
      focusable="false"
      data-swatch={side}
      viewBox="0 0 1 1"
      className="size-6 shrink-0"
    >
      <circle
        className={`${colors.fill} ${colors.rim}`}
        cx={0.5}
        cy={0.5}
        r={DRAWING.checkerRadius}
        strokeWidth={DRAWING.checkerRim}
      />
    </svg>
  );
}
