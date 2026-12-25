import { frameOfIndex, type WinSeries } from "../../domain/replay";
import { percent } from "./chart-view";

/** Props of {@link WinChartTable}. */
export interface WinChartTableProps {
  /** The points the chart draws. */
  readonly drawn: WinSeries;
  /** How many points the whole series has, to say when the chart is reduced. */
  readonly total: number;
  /** The index of the frame shown. */
  readonly index: number;
  /** Whose chance it is: `Your`, `White's` or `Black's`. */
  readonly owner: string;
}

const CELL = "px-2 py-1";

/**
 * The data behind the chart (BG-70): a table of the points drawn, one row each, with the
 * event, the game, the chance to win and the chance of a gammon or better, and a note for a
 * double and for the frame shown. It says when a long replay was reduced. A table is the
 * text alternative that a screen reader can read in the order of the match.
 */
export function WinChartTable({ drawn, total, index, owner }: WinChartTableProps) {
  const points = drawn.runs.flat();
  const reduced = points.length < total;
  return (
    <table className="w-full text-left text-sm">
      <caption className="pb-2 text-left">
        <span className="font-semibold">{`${owner} chance to win by event`}</span>
        {reduced
          ? `. Reduced to ${String(points.length)} of ${total.toLocaleString("en-US")} points, keeping the highs and lows.`
          : "."}
      </caption>
      <thead>
        <tr className="border-b border-ui-border">
          <th scope="col" className={CELL}>
            Event
          </th>
          <th scope="col" className={CELL}>
            Game
          </th>
          <th scope="col" className={CELL}>
            Chance to win
          </th>
          <th scope="col" className={CELL}>
            Gammon or better
          </th>
          <th scope="col" className={CELL}>
            Note
          </th>
        </tr>
      </thead>
      <tbody>
        {points.map((point) => {
          const notes = [
            drawn.doubles.includes(point.index) ? "Double offered" : null,
            point.index === index ? "Shown now" : null,
          ].filter((note) => note !== null);
          return (
            <tr
              key={point.index}
              className={`border-b border-ui-border ${point.index === index ? "font-semibold" : ""}`}
            >
              <th scope="row" className={`${CELL} font-[inherit] tabular-nums`}>
                {frameOfIndex(point.index)}
              </th>
              <td className={`${CELL} tabular-nums`}>{point.game}</td>
              <td className={`${CELL} tabular-nums`}>{percent(point.win)}</td>
              <td className={`${CELL} tabular-nums`}>{percent(point.gammon)}</td>
              <td className={CELL}>{notes.join(", ")}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
