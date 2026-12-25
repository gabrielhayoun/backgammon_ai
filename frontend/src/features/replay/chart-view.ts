/**
 * What the win-probability chart says and reads of a replay (BG-70), as pure functions
 * (TY703, TY713): the entry of each frame for the chart, the markers an event makes, and
 * the sentences of the text alternative. Nothing here works out a chance: the server's
 * numbers are plotted as they came (ADR-003).
 *
 * @packageDocumentation
 */

import type { Side } from "../../domain/board";
import {
  type ChartFacts,
  type ChartFrame,
  type ChartMarker,
  type ChartPlot,
  type ChartPoint,
  frameOfIndex,
  indexOfX,
} from "../../domain/replay";
import type { MatchEvent, ReplayFrame, Seats } from "../../shared/match";

/** The SVG's own units: its view box. The chart scales to the width it is given. */
export const CHART_VIEW = { width: 400, height: 180 } as const;

/** Where the lines are drawn in the view box: room left for the labels, below for games. */
export const CHART_PLOT: ChartPlot = { left: 40, top: 14, width: 352, height: 142 };

/** What the chart is, said under its heading (spec Q008). */
export const CHART_NOTE =
  "The TD network's estimate for a single game, without the cube: not a solved position, and not the match equity.";

/** Why there is no chart for a replay without analysis (spec Q009). */
export const NO_CHART_TEXT =
  "There is no win-probability chart for this replay: the server has no analysis of its positions (it has no network, or no game has been played yet).";

/**
 * What an event is on the chart (spec Q005): a game starts at `game_started`, and a double
 * is offered at `cube_offered`.
 *
 * @param event - An event of the log.
 * @returns Its marker, or `null` for an event that is only a frame.
 */
export function markerOf(event: MatchEvent): ChartMarker | null {
  if (event.type === "game_started") {
    return "game-start";
  }
  return event.type === "cube_offered" ? "double" : null;
}

/**
 * The chart's entry for each frame: the chances of one side, where the frame has an
 * analysis, and its marker.
 *
 * @param frames - The replay's frames.
 * @param side - The side the chart is drawn for: the viewer's.
 * @returns One entry per frame.
 */
export function chartFramesOf(
  frames: readonly ReplayFrame[],
  side: Side,
): readonly ChartFrame[] {
  return frames.map((frame) => {
    const chances = frame.analysis?.[side];
    return {
      chances:
        chances === undefined ? null : { win: chances.win, gammon: chances.gammon },
      marker: markerOf(frame.event),
    };
  });
}

/**
 * Whose chance the chart shows, as the start of a sentence (spec Q014): "Your" for a
 * guest's own seat, and the side's name in hot-seat, where one guest holds both.
 *
 * @param seats - Who sits where.
 * @param side - The side the chart is drawn for.
 * @returns `Your`, `White's` or `Black's`.
 */
export function chartOwner(seats: Seats, side: Side): string {
  if (seats.white.id !== seats.black.id) {
    return "Your";
  }
  return side === "white" ? "White's" : "Black's";
}

/**
 * A chance as a whole percent.
 *
 * @param chance - From 0 to 1.
 * @returns Such as `52%`.
 */
export function percent(chance: number): string {
  return `${String(Math.round(chance * 100))}%`;
}

function event(point: ChartPoint): string {
  return String(frameOfIndex(point.index));
}

/**
 * The text alternative of the chart: where the chance to win starts, its biggest swing and
 * where it ends (spec Q007).
 *
 * @param facts - The facts of the whole series (not of a reduced one).
 * @param owner - Whose chance it is, from {@link chartOwner}.
 * @returns A sentence.
 */
export function chartSummary(facts: ChartFacts, owner: string): string {
  const { first, last, swing, games } = facts;
  if (first.index === last.index) {
    return `${owner} chance to win is ${percent(first.win)} at event ${event(first)}, the only position the network valued.`;
  }
  const lead =
    games > 1
      ? `Over ${String(games)} games, ${owner === "Your" ? "your" : owner}`
      : owner;
  const start = `${lead} chance to win starts at ${percent(first.win)} (event ${event(first)})`;
  const end = `ends at ${percent(last.win)} (event ${event(last)})`;
  if (swing === null) {
    return `${start} and ${end}, with no swing.`;
  }
  return `${start}, the biggest swing is from ${percent(swing.from.win)} to ${percent(swing.to.win)} (events ${event(swing.from)} to ${event(swing.to)}), and it ${end}.`;
}

/**
 * The chance at the frame shown, in a sentence (spec Q007).
 *
 * @param point - The frame's point, or `null` when it has none.
 * @param owner - Whose chance it is, from {@link chartOwner}.
 * @returns A sentence.
 */
export function chanceNow(point: ChartPoint | null, owner: string): string {
  return point === null
    ? "The network gives no estimate for this event."
    : `${owner} chance to win: ${percent(point.win)}, gammon or better: ${percent(point.gammon)}.`;
}

/**
 * The frame a pointer on the chart means (spec Q006).
 *
 * @param clientX - The pointer's x in the page.
 * @param left - The SVG's left edge in the page.
 * @param width - The width the SVG is drawn at.
 * @param count - How many frames the replay has.
 * @returns The index of the nearest frame, or `null` for an element with no width.
 */
export function indexOfPointer(
  clientX: number,
  left: number,
  width: number,
  count: number,
): number | null {
  return width <= 0
    ? null
    : indexOfX(((clientX - left) / width) * CHART_VIEW.width, count, CHART_PLOT);
}
