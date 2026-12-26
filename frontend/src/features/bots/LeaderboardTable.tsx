import { useId, useState } from "react";

import type { BotCatalogue } from "../../shared/match";
import { IntervalBar } from "./IntervalBar";
import {
  DEFAULT_SORTING,
  intervalScale,
  type LeaderboardRow,
  nextSorting,
  pubevalRecords,
  sortRows,
  type Sorting,
  type SortKey,
  toRows,
} from "./leaderboard";
import {
  COLUMN_NAMES,
  matchesCell,
  NOT_MEASURED,
  pubevalRange,
  pubevalValue,
  ratingCell,
  sortedByText,
} from "./leaderboard-text";

/** Props of {@link LeaderboardTable}. */
export interface LeaderboardTableProps {
  readonly catalogue: BotCatalogue;
}

const FOCUS =
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ui-focus";
const CELL = "px-2 py-2 align-top sm:px-3";
/** The matches column gives way on a phone, where the PubEval column needs the room. */
const WIDE_ONLY = "hidden sm:table-cell";

interface HeaderProps {
  readonly column: SortKey;
  readonly sorting: Sorting;
  readonly onSort: (key: SortKey) => void;
}

function Header({ column, sorting, onSort }: HeaderProps) {
  const active = sorting.key === column;
  return (
    <th
      scope="col"
      aria-sort={active ? sorting.direction : undefined}
      className={`px-2 py-2 text-left align-bottom font-semibold sm:px-3 ${column === "matches" ? WIDE_ONLY : ""}`}
    >
      <button
        type="button"
        onClick={() => {
          onSort(column);
        }}
        className={`inline-flex items-center gap-1 rounded-md text-left font-semibold ${FOCUS}`}
      >
        {COLUMN_NAMES[column]}
        <span aria-hidden className="text-ui-text-muted">
          {active ? (sorting.direction === "ascending" ? "▲" : "▼") : "↕"}
        </span>
      </button>
    </th>
  );
}

interface BotRowProps {
  readonly row: LeaderboardRow;
  readonly scale: ReturnType<typeof intervalScale>;
}

function BotRow({ row, scale }: BotRowProps) {
  const { bot, rank } = row;
  const record = bot.rating?.vsPubEval ?? null;
  return (
    <tr className="border-t border-ui-border">
      <td className={CELL}>{rank === null ? "—" : String(rank)}</td>
      <th scope="row" className={`${CELL} text-left font-semibold`}>
        {bot.name}
        {bot.available ? null : (
          <span className="block text-sm font-normal text-ui-text-muted">
            Not available right now
          </span>
        )}
      </th>
      <td className={CELL}>{ratingCell(bot.rating)}</td>
      <td className={`${CELL} ${WIDE_ONLY}`}>{matchesCell(bot.rating)}</td>
      <td className={CELL}>
        {record === null ? (
          <span className="text-ui-text-muted">{NOT_MEASURED}</span>
        ) : (
          <>
            {pubevalValue(record)}{" "}
            <span className="block sm:inline">{pubevalRange(record)}</span>
            <IntervalBar record={record} scale={scale} />
          </>
        )}
      </td>
    </tr>
  );
}

/**
 * The ranking of the bots (BG-71): one row per bot of the catalogue with its rank by FIBS
 * rating, its rating, its rated matches, and its points per game against PubEval with the
 * 95% interval, as numbers and as a bar on one shared scale. The columns sort by keyboard
 * and by pointer: each header is a button, the sorted column says its order in
 * `aria-sort`, and a polite live region announces the new order. The ranking itself never
 * changes with the sorting. Where the table is wider than the screen it scrolls inside a
 * focusable region, so a phone reads it by scrolling, not by zooming.
 */
export function LeaderboardTable({ catalogue }: LeaderboardTableProps) {
  const [sorting, setSorting] = useState(DEFAULT_SORTING);
  const [announced, setAnnounced] = useState("");
  const captionId = useId();
  const rows = sortRows(toRows(catalogue), sorting);
  const scale = intervalScale(pubevalRecords(catalogue));

  function sortBy(key: SortKey): void {
    const next = nextSorting(sorting, key);
    setSorting(next);
    setAnnounced(sortedByText(next));
  }

  return (
    <div className="grid gap-1">
      <div
        role="region"
        aria-labelledby={captionId}
        // A region that scrolls takes the focus, so the keyboard can scroll it (axe's
        // scrollable-region-focusable).
        // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
        tabIndex={0}
        className={`overflow-x-auto rounded-md ${FOCUS}`}
      >
        <table className="w-full border-collapse sm:min-w-[34rem]">
          <caption id={captionId} className="sr-only">
            The bots, ranked by rating
          </caption>
          <thead>
            <tr>
              <th
                scope="col"
                className="px-2 py-2 sm:px-3 text-left align-bottom font-semibold"
              >
                Rank
              </th>
              <Header column="name" sorting={sorting} onSort={sortBy} />
              <Header column="rating" sorting={sorting} onSort={sortBy} />
              <Header column="matches" sorting={sorting} onSort={sortBy} />
              <Header column="pubeval" sorting={sorting} onSort={sortBy} />
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <BotRow key={row.bot.id} row={row} scale={scale} />
            ))}
          </tbody>
        </table>
      </div>
      <p role="status" className="sr-only">
        {announced}
      </p>
    </div>
  );
}
