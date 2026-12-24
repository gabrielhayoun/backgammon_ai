import { centerOf, type PlacedChecker, type Vec2 } from "../../domain/board";
import type { MarkerShape } from "../../domain/theme";
import { type CheckerColors, CHECKER_COLORS } from "./board-colors";
import { DRAWING, slabRect } from "./board-drawing";

/** Props of {@link Checker}. */
export interface CheckerProps {
  /** The checker and where the geometry puts it. */
  readonly checker: PlacedChecker;
  /** The marker the theme gives the checker's side. */
  readonly marker: MarkerShape;
  /** Pixels per checker diameter. */
  readonly unit: number;
}

/**
 * Draws one checker: a disc with its rim and its side's marker on a point or the bar, or
 * a slab seen edge-on in a tray, where a marker would be too small to see. The group
 * carries the checker's id.
 */
export function Checker({ checker, marker, unit }: CheckerProps) {
  const colors = CHECKER_COLORS[checker.side];
  if (checker.place.kind === "off") {
    const slab = slabRect(checker.rect, unit);
    return (
      <g data-checker={checker.id}>
        <rect
          className={`${colors.fill} ${colors.rim}`}
          x={slab.x}
          y={slab.y}
          width={slab.width}
          height={slab.height}
          rx={DRAWING.slabCorner * unit}
          strokeWidth={DRAWING.slabRim * unit}
        />
      </g>
    );
  }
  const center = centerOf(checker.rect);
  return (
    <g data-checker={checker.id}>
      <circle
        className={`${colors.fill} ${colors.rim}`}
        cx={center.x}
        cy={center.y}
        r={DRAWING.checkerRadius * unit}
        strokeWidth={DRAWING.checkerRim * unit}
      />
      <CheckerMarker shape={marker} center={center} unit={unit} colors={colors} />
    </g>
  );
}

/** Props of {@link CheckerMarker}. */
interface CheckerMarkerProps {
  readonly shape: MarkerShape;
  readonly center: Vec2;
  readonly unit: number;
  readonly colors: CheckerColors;
}

/** Draws a side's marker shape on a disc, so that the sides differ by more than colour. */
function CheckerMarker({ shape, center, unit, colors }: CheckerMarkerProps) {
  const { x, y } = center;
  switch (shape) {
    case "none":
      return null;
    case "dot":
      return (
        <circle
          data-marker="dot"
          className={colors.markerFill}
          cx={x}
          cy={y}
          r={DRAWING.markerDotRadius * unit}
        />
      );
    case "ring":
      return (
        <circle
          data-marker="ring"
          className={colors.markerStroke}
          fill="none"
          cx={x}
          cy={y}
          r={DRAWING.markerRingRadius * unit}
          strokeWidth={DRAWING.markerRingWidth * unit}
        />
      );
    case "cross": {
      const arm = DRAWING.markerCrossArm * unit;
      return (
        <path
          data-marker="cross"
          className={colors.markerStroke}
          fill="none"
          d={`M ${String(x - arm)} ${String(y)} H ${String(x + arm)} M ${String(x)} ${String(y - arm)} V ${String(y + arm)}`}
          strokeWidth={DRAWING.markerCrossWidth * unit}
          strokeLinecap="round"
        />
      );
    }
    case "diamond": {
      const half = DRAWING.markerDiamond * unit;
      return (
        <polygon
          data-marker="diamond"
          className={colors.markerFill}
          points={`${String(x)},${String(y - half)} ${String(x + half)},${String(y)} ${String(x)},${String(y + half)} ${String(x - half)},${String(y)}`}
        />
      );
    }
  }
}
