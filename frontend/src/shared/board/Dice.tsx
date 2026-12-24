import {
  centerOf,
  type DieValue,
  type Rect,
  type Side,
  type Vec2,
} from "../../domain/board";
import { DIE_COLORS, type DieColors } from "./board-colors";
import { diceRects, diePipOffsets, DRAWING } from "./board-drawing";

/** Props of {@link Dice}. */
export interface DiceProps {
  /** Whose dice they are; they take that side's colours. */
  readonly roller: Side;
  readonly values: readonly [DieValue, DieValue];
  /** The centre of the pair, from the geometry (`diceAnchor`). */
  readonly anchor: Vec2;
  /** Pixels per checker diameter. */
  readonly unit: number;
}

/** Draws the two dice of a roll, side by side, in the roller's colours. */
export function Dice({ roller, values, anchor, unit }: DiceProps) {
  const [firstRect, secondRect] = diceRects(anchor, unit);
  const colors = DIE_COLORS[roller];
  return (
    <g data-dice={roller}>
      <Die value={values[0]} rect={firstRect} colors={colors} unit={unit} />
      <Die value={values[1]} rect={secondRect} colors={colors} unit={unit} />
    </g>
  );
}

/** Props of {@link Die}. */
interface DieProps {
  readonly value: DieValue;
  readonly rect: Rect;
  readonly colors: DieColors;
  readonly unit: number;
}

/** Draws one die: a rounded square with the pips of its value. */
function Die({ value, rect, colors, unit }: DieProps) {
  const center = centerOf(rect);
  const offset = DRAWING.pipOffset * unit;
  return (
    <g data-die={value}>
      <rect
        className={`${colors.face} ${colors.edge}`}
        x={rect.x}
        y={rect.y}
        width={rect.width}
        height={rect.height}
        rx={DRAWING.dieCorner * unit}
        strokeWidth={DRAWING.dieEdge * unit}
      />
      {diePipOffsets(value).map((pip, index) => (
        // A face's pips never move or change, so their order is their identity (TY707).
        <circle
          key={index}
          className={colors.pip}
          cx={center.x + pip.x * offset}
          cy={center.y + pip.y * offset}
          r={DRAWING.pipRadius * unit}
        />
      ))}
    </g>
  );
}
