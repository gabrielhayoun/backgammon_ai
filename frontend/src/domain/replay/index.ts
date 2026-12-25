/**
 * Replay navigation (BG-45) and the win-probability chart (BG-70): which frame a step, a
 * jump or a URL reaches, and the points and scales of the chart. Pure TypeScript, and no
 * rules of backgammon: the frames are the server's (ADR-003).
 *
 * @packageDocumentation
 */

export type { FrameMarks, ReplayCommand } from "./replay-navigation";
export {
  canMoveThrough,
  frameOfIndex,
  indexOfFrame,
  moveThrough,
} from "./replay-navigation";

export type {
  ChartChances,
  ChartFacts,
  ChartFrame,
  ChartMarker,
  ChartPlot,
  ChartPoint,
  ChartSwing,
  WinSeries,
} from "./win-chart";
export {
  bandPath,
  chartFacts,
  indexOfX,
  linePath,
  MAX_CHART_POINTS,
  pointAt,
  reduceSeries,
  winSeries,
  xOfIndex,
  yOfChance,
} from "./win-chart";
