import { useRef } from "react";

import {
  bandPath,
  type ChartPoint,
  frameOfIndex,
  linePath,
  pointAt,
  type WinSeries,
  xOfIndex,
  yOfChance,
} from "../../domain/replay";
import { CHART_PLOT as PLOT, CHART_VIEW as VIEW } from "./chart-view";
import { useChartSeek } from "./use-chart-seek";

/** Props of {@link WinChartPlot}. */
export interface WinChartPlotProps {
  /** The points to draw: the series, reduced to a bounded number (spec Q004). */
  readonly drawn: WinSeries;
  /** The whole series, for the point under the cursor and under each double. */
  readonly series: WinSeries;
  /** The index of the frame shown. */
  readonly index: number;
  /** The id of the text that names the image. */
  readonly labelledBy: string;
  /** The viewer moves to the frame with this `seq`. */
  readonly onSeek: (frame: number) => void;
}

const LEVELS = [1, 0.5, 0] as const;
const LABEL_SIZE = 13;
const DIAMOND = 6;

function percentLabel(level: number): string {
  return `${String(Math.round(level * 100))}%`;
}

function Diamond({ x, y }: { readonly x: number; readonly y: number }) {
  return (
    <path
      data-part="double"
      d={`M${String(x)} ${String(y - DIAMOND)}l${String(DIAMOND)} ${String(DIAMOND)}l${String(-DIAMOND)} ${String(DIAMOND)}l${String(-DIAMOND)} ${String(-DIAMOND)}z`}
      strokeWidth={1.5}
      className="fill-ui-text stroke-ui-surface"
    />
  );
}

/**
 * The chart's SVG (BG-70): the 0, 50 and 100% lines, for each game a lighter band and a
 * dashed line of the chance of a gammon or better under a solid line of the chance of a
 * win, a dotted line and a label at each game's start, a diamond on each double, and the
 * cursor on the frame shown. Everything is placed by the domain's scales and coloured with
 * tokens (ADR-008); the two series differ in line style and band, not only in colour
 * (spec N004). The image is named by the summary, and a click moves the viewer (spec Q006).
 */
export function WinChartPlot({
  drawn,
  series,
  index,
  labelledBy,
  onSeek,
}: WinChartPlotProps) {
  const svg = useRef<SVGSVGElement>(null);
  const { count } = series;
  useChartSeek(svg, count, (target) => {
    onSeek(frameOfIndex(target));
  });
  const x = (frame: number) => xOfIndex(frame, count, PLOT);
  const bottom = PLOT.top + PLOT.height;
  const now: ChartPoint | null = pointAt(series, index);
  return (
    <svg
      ref={svg}
      viewBox={`0 0 ${String(VIEW.width)} ${String(VIEW.height)}`}
      role="img"
      aria-labelledby={labelledBy}
      className="h-auto w-full cursor-pointer"
    >
      {LEVELS.map((level) => (
        <g key={level}>
          <line
            x1={PLOT.left}
            x2={PLOT.left + PLOT.width}
            y1={yOfChance(level, PLOT)}
            y2={yOfChance(level, PLOT)}
            strokeWidth={1}
            className="stroke-ui-border"
          />
          <text
            x={PLOT.left - 6}
            y={yOfChance(level, PLOT)}
            textAnchor="end"
            dominantBaseline="middle"
            fontSize={LABEL_SIZE}
            className="fill-ui-text-muted"
          >
            {percentLabel(level)}
          </text>
        </g>
      ))}
      {drawn.runs.map((run) => (
        <g key={run[0]?.index}>
          <path
            data-part="gammon-band"
            d={bandPath(run, count, PLOT)}
            fillOpacity={0.18}
            className="fill-ui-accent"
          />
          <path
            data-part="gammon-line"
            d={linePath(run, count, PLOT, "gammon")}
            strokeWidth={1.5}
            strokeDasharray="5 3"
            className="fill-none stroke-ui-text-muted"
          />
        </g>
      ))}
      {series.starts.map((start, game) => (
        <g key={start} data-part="game-start">
          <line
            x1={x(start)}
            x2={x(start)}
            y1={PLOT.top}
            y2={bottom}
            strokeWidth={1.5}
            strokeDasharray="1 4"
            strokeLinecap="round"
            className="stroke-ui-text-muted"
          />
          <text
            x={x(start) + (x(start) > PLOT.left + PLOT.width - 24 ? -3 : 3)}
            y={bottom + 16}
            textAnchor={x(start) > PLOT.left + PLOT.width - 24 ? "end" : "start"}
            fontSize={LABEL_SIZE}
            className="fill-ui-text-muted"
          >
            {`G${String(game + 1)}`}
          </text>
        </g>
      ))}
      {drawn.runs.map((run) => (
        <path
          key={run[0]?.index}
          data-part="win-line"
          d={linePath(run, count, PLOT, "win")}
          strokeWidth={2.5}
          strokeLinejoin="round"
          strokeLinecap="round"
          className="fill-none stroke-ui-accent"
        />
      ))}
      {series.doubles.map((double) => (
        <Diamond
          key={double}
          x={x(double)}
          y={yOfChance(pointAt(series, double)?.win ?? 0.5, PLOT)}
        />
      ))}
      <line
        data-part="cursor"
        x1={x(index)}
        x2={x(index)}
        y1={PLOT.top}
        y2={bottom}
        strokeWidth={2}
        className="stroke-ui-text"
      />
      {now === null ? null : (
        <circle
          data-part="cursor-dot"
          cx={x(index)}
          cy={yOfChance(now.win, PLOT)}
          r={4.5}
          strokeWidth={2}
          className="fill-ui-text stroke-ui-surface"
        />
      )}
    </svg>
  );
}
