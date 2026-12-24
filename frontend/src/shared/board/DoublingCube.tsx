import type { CubeState, Vec2 } from "../../domain/board";
import { BOARD_COLORS } from "./board-colors";
import { cubeFaceText, cubeFontSize, cubeRect, DRAWING } from "./board-drawing";

/** Props of {@link DoublingCube}. */
export interface DoublingCubeProps {
  readonly cube: CubeState;
  /** The cube's centre on its rail, from the geometry (`cubeAnchor`). */
  readonly anchor: Vec2;
  /** Pixels per checker diameter. */
  readonly unit: number;
}

/** Draws the doubling cube with the value its face shows: 64 while the cube is at 1. */
export function DoublingCube({ cube, anchor, unit }: DoublingCubeProps) {
  const rect = cubeRect(anchor, unit);
  const face = cubeFaceText(cube.value);
  return (
    <g data-cube={cube.owner}>
      <rect
        className={`${BOARD_COLORS.cubeFace} ${BOARD_COLORS.cubeEdge}`}
        x={rect.x}
        y={rect.y}
        width={rect.width}
        height={rect.height}
        rx={DRAWING.cubeCorner * unit}
        strokeWidth={DRAWING.cubeEdge * unit}
      />
      <text
        className={BOARD_COLORS.cubeText}
        x={anchor.x}
        y={anchor.y}
        textAnchor="middle"
        dominantBaseline="central"
        fontSize={cubeFontSize(face, unit)}
        fontWeight={700}
      >
        {face}
      </text>
    </g>
  );
}
