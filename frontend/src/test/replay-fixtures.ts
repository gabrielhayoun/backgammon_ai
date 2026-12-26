/**
 * The recorded match of the golden protocol fixtures (BG-45), parsed: Alice's 5-point
 * match against Random, as the server replayed it (23 events, two games, the second a
 * Crawford game), the snapshot it ends in, and a page of her history. Tests start from
 * these values and change what a scenario needs.
 */

import type { z } from "zod";

import {
  zMatchHistory,
  zMatchReplay,
  zMatchSnapshot,
} from "../shared/api/generated/zod.gen";
import { fixtureValue } from "./protocol-frames";

/** A replay page as it travels, after the generated schema has read it. */
export type WireReplay = z.output<typeof zMatchReplay>;
/** A history page as it travels. */
export type WireHistory = z.output<typeof zMatchHistory>;
/** One line of the history as it travels. */
export type WireSummary = WireHistory["matches"][number];
/** A replay frame as it travels. */
export type WireFrame = WireReplay["frames"][number];

/** Alice's whole match, in one page of 23 frames. */
export const FINISHED_REPLAY: WireReplay = zMatchReplay.parse(
  fixtureValue("match-replay-finished"),
);

/**
 * Alice against Claude Opus 5.5, ten frames so far (BG-66): Claude commented on its plays
 * at frames 6 and 10.
 */
export const COMMENTED_REPLAY: WireReplay = zMatchReplay.parse(
  fixtureValue("match-replay-commented"),
);

/** The match as `GET /api/v1/matches/{id}` serves it once it is over. */
export const FINAL_SNAPSHOT = zMatchSnapshot.parse(
  fixtureValue("match-snapshot-finished"),
);

/** A page of Alice's history: a hot-seat match in progress, one won, one lost. */
export const HISTORY_PAGE: WireHistory = zMatchHistory.parse(
  fixtureValue("match-history-page"),
);

/** The id of the recorded match. */
export const RECORDED_MATCH_ID = FINISHED_REPLAY.match_id;

/**
 * The same match as it is while it is played: its first frames only.
 *
 * @param frames - How many frames it has so far.
 * @returns The replay of a match in progress.
 */
export function replayInProgress(frames: number): WireReplay {
  return {
    ...FINISHED_REPLAY,
    status: "in_progress",
    version: frames,
    frames: FINISHED_REPLAY.frames.slice(0, frames),
  };
}

/**
 * The history split into pages of the given size, linked by cursors the way the API
 * links them: each page's `next_cursor` is what asks for the next one, and the last has
 * none.
 *
 * @param matches - The matches, newest first.
 * @param size - How many a page holds.
 * @returns The pages, each with the cursor that asks for it (`null` for the first).
 */
export function historyPages(
  matches: readonly WireSummary[],
  size: number,
): readonly { readonly cursor: string | null; readonly page: WireHistory }[] {
  const pages: { cursor: string | null; page: WireHistory }[] = [];
  for (let start = 0; start < matches.length; start += size) {
    const next =
      start + size < matches.length ? `page-${String(pages.length + 2)}` : null;
    pages.push({
      cursor: start === 0 ? null : `page-${String(pages.length + 1)}`,
      page: { matches: matches.slice(start, start + size), next_cursor: next },
    });
  }
  return pages;
}

/**
 * Illustrative chances of White's win by `seq` for Alice's recorded match, on the frames
 * that show a position (BG-70): the golden replay's frames carry `analysis: null`. A
 * game's ending is exact (1 or 0), and the others are made up to give the chart a shape:
 * the biggest swing is event 10 to 11 (60% to 35%).
 */
export const ILLUSTRATIVE_WHITE_WIN: Readonly<Record<number, number>> = {
  4: 0.52,
  5: 0.6,
  6: 0.6,
  7: 0.6,
  8: 0.6,
  9: 0.6,
  10: 0.6,
  11: 0.35,
  12: 0.35,
  13: 1,
  14: 1,
  16: 0.5,
  17: 0.55,
  18: 0.55,
  19: 0.45,
  20: 0.45,
  21: 0,
  22: 0,
  23: 0,
};

function sideChances(win: number) {
  const gammon = win === 0 || win === 1 ? 0 : Math.round(win * 25) / 100;
  return { win, gammon, backgammon: 0, equity: Math.round((2 * win - 1) * 100) / 100 };
}

/**
 * The recorded match with the network's analysis on the frames of {@link
 * ILLUSTRATIVE_WHITE_WIN}, and none on the others (as BG-64 serves it).
 *
 * @param replay - A replay whose frames carry `analysis: null`.
 * @returns The same replay with analyses.
 */
export function withAnalysis(replay: WireReplay): WireReplay {
  return {
    ...replay,
    frames: replay.frames.map((frame) => {
      const win = ILLUSTRATIVE_WHITE_WIN[frame.seq];
      return win === undefined
        ? frame
        : {
            ...frame,
            analysis: {
              white: sideChances(win),
              black: sideChances(Math.round((1 - win) * 100) / 100),
            },
          };
    }),
  };
}
