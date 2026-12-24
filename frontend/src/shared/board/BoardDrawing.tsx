import {
  BOARD_TARGETS,
  type BoardGeometry,
  type BoardTarget,
  type BoardView,
  POINT_NUMBERS,
  type Rect,
  SIDES,
  targetKey,
  targetRect,
} from "../../domain/board";
import { useTheme } from "../theme";
import { BOARD_COLORS } from "./board-colors";
import {
  DRAWING,
  insetRect,
  type StackCount,
  stackCounts,
  trayCompartment,
} from "./board-drawing";
import { liftedChecker } from "./board-pointer";
import { Checker } from "./Checker";
import { Dice } from "./Dice";
import { DoublingCube } from "./DoublingCube";
import type { FloatingChecker } from "./use-board-drag";

/** Props of {@link BoardDrawing}. */
export interface BoardDrawingProps {
  /** The layout the drawing follows; the overlay uses the same one. */
  readonly geometry: BoardGeometry;
  readonly view: BoardView;
  readonly highlights: readonly BoardTarget[];
  /** The target whose checker is picked up, outlined with dashes (BG-27). */
  readonly selected?: BoardTarget | null;
  /** A checker being dragged: drawn under the pointer instead of on its stack. */
  readonly floating?: FloatingChecker | null;
}

/** The dash and the gap of the selection's outline, in checker diameters. */
const SELECTION_DASH: readonly number[] = Object.freeze([0.25, 0.15]);

function rectAttributes(rect: Rect) {
  return { x: rect.x, y: rect.y, width: rect.width, height: rect.height };
}

/**
 * Draws the board as SVG from its geometry, in the theme's token colours: the frame, the
 * fields, the bar, the cube rail and the trays, the points, the checkers (keyed by their
 * ids, with their markers), the counts of tall stacks, the highlights, the selection
 * (dashed), the dice, the cube, and a dragged checker under the pointer. The drawing is
 * decorative: `aria-hidden`, with nothing focusable inside; the overlay gives the board
 * its roles, names and focus (ADR-007).
 */
export function BoardDrawing({
  geometry,
  view,
  highlights,
  selected = null,
  floating = null,
}: BoardDrawingProps) {
  const theme = useTheme();
  const unit = geometry.unit;
  const placed = geometry.layoutCheckers(view.position);
  const floatingAt = floating?.at ?? null;
  const lifted =
    floating === null || floatingAt === null
      ? undefined
      : liftedChecker(placed, floating.side, floating.target);
  const checkers =
    lifted === undefined
      ? placed
      : placed.filter((checker) => checker.id !== lifted.id);
  const highlightWidth = DRAWING.highlightWidth * unit;
  // Each highlighted target once, in the targets' order, however the caller lists them.
  const highlighted = new Set(highlights.map(targetKey));
  const outlined = BOARD_TARGETS.filter((target) => highlighted.has(targetKey(target)));
  return (
    <svg
      aria-hidden="true"
      focusable="false"
      data-testid="board-drawing"
      className="absolute inset-0 block size-full"
      viewBox={`0 0 ${String(geometry.width)} ${String(geometry.height)}`}
    >
      <rect
        className={BOARD_COLORS.frame}
        width={geometry.width}
        height={geometry.height}
        rx={DRAWING.frameCorner * unit}
      />
      <rect
        className={BOARD_COLORS.bed}
        {...rectAttributes(geometry.fieldRect("outer"))}
      />
      <rect
        className={BOARD_COLORS.bed}
        {...rectAttributes(geometry.fieldRect("home"))}
      />
      <rect
        className={BOARD_COLORS.bar}
        {...rectAttributes(targetRect(geometry, { kind: "bar" }))}
      />
      <rect
        className={BOARD_COLORS.tray}
        {...rectAttributes(geometry.cubeRailRect())}
      />
      {SIDES.map((side) => (
        <rect
          key={side}
          className={BOARD_COLORS.tray}
          {...rectAttributes(trayCompartment(geometry, side))}
        />
      ))}
      {POINT_NUMBERS.map((point) => (
        <polygon
          key={point}
          data-point={point}
          className={point % 2 === 1 ? BOARD_COLORS.oddPoint : BOARD_COLORS.evenPoint}
          points={geometry
            .pointTriangle(point)
            .map(({ x, y }) => `${String(x)},${String(y)}`)
            .join(" ")}
        />
      ))}
      {checkers.map((checker) => (
        <Checker
          key={checker.id}
          checker={checker}
          marker={theme.checkers[checker.side].marker.shape}
          unit={unit}
        />
      ))}
      {stackCounts(checkers).map((count) => (
        <StackCountBadge key={count.id} count={count} unit={unit} />
      ))}
      {outlined.map((target) => (
        <rect
          key={targetKey(target)}
          data-highlight={targetKey(target)}
          className={BOARD_COLORS.highlight}
          fill="none"
          strokeWidth={highlightWidth}
          {...rectAttributes(
            insetRect(targetRect(geometry, target), highlightWidth / 2),
          )}
        />
      ))}
      {view.dice.kind === "rolled" && (
        <Dice
          roller={view.dice.roller}
          values={view.dice.values}
          anchor={geometry.diceAnchor(view.dice.roller)}
          unit={unit}
        />
      )}
      <DoublingCube
        cube={view.cube}
        anchor={geometry.cubeAnchor(view.cube.owner)}
        unit={unit}
      />
      {selected === null ? null : (
        <rect
          data-selected={targetKey(selected)}
          className={BOARD_COLORS.highlight}
          fill="none"
          strokeWidth={highlightWidth}
          strokeDasharray={SELECTION_DASH.map((dash) => dash * unit).join(" ")}
          {...rectAttributes(
            insetRect(targetRect(geometry, selected), highlightWidth / 2),
          )}
        />
      )}
      {lifted === undefined || floatingAt === null ? null : (
        <Checker
          checker={{
            ...lifted,
            rect: {
              x: floatingAt.x - unit / 2,
              y: floatingAt.y - unit / 2,
              width: unit,
              height: unit,
            },
          }}
          marker={theme.checkers[lifted.side].marker.shape}
          unit={unit}
        />
      )}
    </svg>
  );
}

/** Props of {@link StackCountBadge}. */
interface StackCountBadgeProps {
  readonly count: StackCount;
  readonly unit: number;
}

/**
 * Draws how many checkers a tall stack holds, on its top checker, in the UI surface and
 * text colours, whose contrast every preset guarantees.
 */
function StackCountBadge({ count, unit }: StackCountBadgeProps) {
  return (
    <g data-count={count.id}>
      <circle
        className={`${BOARD_COLORS.countFill} ${BOARD_COLORS.countRim}`}
        cx={count.center.x}
        cy={count.center.y}
        r={DRAWING.countRadius * unit}
        strokeWidth={DRAWING.countRim * unit}
      />
      <text
        className={BOARD_COLORS.countText}
        x={count.center.x}
        y={count.center.y}
        textAnchor="middle"
        dominantBaseline="central"
        fontSize={DRAWING.countFont * unit}
        fontWeight={700}
      >
        {count.count}
      </text>
    </g>
  );
}
