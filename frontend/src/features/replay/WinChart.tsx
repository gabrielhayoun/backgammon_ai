import { useId, useRef, useState } from "react";

import {
  chartFacts,
  frameOfIndex,
  pointAt,
  type ReplayCommand,
  reduceSeries,
  type WinSeries,
} from "../../domain/replay";
import { OUTLINED_BUTTON, PANEL } from "../../shared/match-ui";
import { CHART_NOTE, chanceNow, chartSummary, NO_CHART_TEXT } from "./chart-view";
import { useReplayKeys } from "./use-replay-keys";
import { WinChartLegend } from "./WinChartLegend";
import { WinChartPlot } from "./WinChartPlot";
import { WinChartTable } from "./WinChartTable";

/** Props of {@link WinChart}. */
export interface WinChartProps {
  /** The chart's points, from the replay's analyses (not reduced). */
  readonly series: WinSeries;
  /** The index of the frame shown: the chart reads it, the viewer owns it (TY710). */
  readonly index: number;
  /** Whose chance it is: `Your`, `White's` or `Black's`. */
  readonly owner: string;
  /** The viewer moves to the frame with this `seq`, as its scrubber does. */
  readonly onSeek: (frame: number) => void;
  /** A key of the replay was pressed while the focus was in the chart's section. */
  readonly onCommand: (command: ReplayCommand) => void;
}

/**
 * The win-probability chart of the replay viewer (BG-70, FR-207): the chance that the
 * viewer's side wins after each event, as the TD network estimates it, with the chance of
 * a gammon or better as a lighter band, the games' boundaries, the doubles and a cursor on
 * the frame shown. It is a view of the scrubber, not a control of its own: a click asks
 * the viewer to move, the keys of the viewer work while the focus is in this section, and
 * the only tab stop it adds is the toggle of its data table. Its text alternative states
 * the start, the biggest swing and the end; a caption gives the chance at the frame shown
 * and says what the numbers are. With no analysis in the replay it shows no chart and says
 * why. Everything derives from `series` and `index` (TY713); the only state is whether the
 * table is open.
 */
export function WinChart({ series, index, owner, onSeek, onCommand }: WinChartProps) {
  const section = useRef<HTMLElement>(null);
  const headingId = useId();
  const summaryId = useId();
  const tableId = useId();
  const [open, setOpen] = useState(false);
  useReplayKeys(section, onCommand);

  const facts = chartFacts(series);
  const total = series.runs.reduce((sum, run) => sum + run.length, 0);
  return (
    <section ref={section} aria-labelledby={headingId} className={PANEL}>
      <h2 id={headingId} className="text-xl font-bold">
        Win probability
      </h2>
      {facts === null ? (
        <p>{NO_CHART_TEXT}</p>
      ) : (
        <>
          <p className="text-sm text-ui-text-muted">{CHART_NOTE}</p>
          <p id={summaryId}>{chartSummary(facts, owner)}</p>
          <WinChartPlot
            drawn={reduceSeries(series)}
            series={series}
            index={index}
            labelledBy={summaryId}
            onSeek={onSeek}
          />
          <p className="tabular-nums">
            {`Event ${String(frameOfIndex(index))}: ${chanceNow(pointAt(series, index), owner)}`}
          </p>
          <WinChartLegend />
          <button
            type="button"
            aria-expanded={open}
            aria-controls={tableId}
            className={`justify-self-start ${OUTLINED_BUTTON}`}
            onClick={() => {
              setOpen(!open);
            }}
          >
            {open ? "Hide data table" : "Show data table"}
          </button>
          <div id={tableId} hidden={!open}>
            {open ? (
              <WinChartTable
                drawn={reduceSeries(series)}
                total={total}
                index={index}
                owner={owner}
              />
            ) : null}
          </div>
        </>
      )}
    </section>
  );
}
