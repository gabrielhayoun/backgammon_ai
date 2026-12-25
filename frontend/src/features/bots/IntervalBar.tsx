import type { PubEvalRecord } from "../../shared/match";
import { barGeometry, type Scale } from "./leaderboard";

/** Props of {@link IntervalBar}. */
export interface IntervalBarProps {
  readonly record: PubEvalRecord;
  /** The scale all the bars of the table share. */
  readonly scale: Scale;
}

/**
 * A result against PubEval as a bar (BG-71): the 95% interval as a stretch of the track,
 * the measured value as a tick on it, and zero, PubEval's own result, as a line. It is
 * decoration: the cell beside it says the same numbers as text, so it is hidden from
 * screen readers. Colours come from the theme.
 */
export function IntervalBar({ record, scale }: IntervalBarProps) {
  const { left, width, point, zero } = barGeometry(record, scale);
  return (
    <div aria-hidden className="relative mt-1 h-3 w-full rounded-sm bg-ui-border">
      <div
        className="absolute inset-y-0 rounded-sm bg-ui-accent opacity-60"
        style={{ left: `${String(left)}%`, width: `${String(width)}%` }}
      />
      <div
        className="absolute inset-y-0 w-px bg-ui-text-muted"
        style={{ left: `${String(zero)}%` }}
      />
      <div
        className="absolute -inset-y-0.5 w-1 -translate-x-1/2 rounded-sm bg-ui-text"
        style={{ left: `${String(point)}%` }}
      />
    </div>
  );
}
