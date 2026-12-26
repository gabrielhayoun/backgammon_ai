/**
 * The arena's wire values for tests (BG-71), built from the golden protocol fixtures
 * (BG-67): each fixture is parsed with its generated schema, and the builders change only
 * what a scenario needs. The players are the fixtures' (a Claude model and the TD
 * network), so no real model is ever called: the names are text.
 */

import { z } from "zod";

import type { ExhibitionSummary, Exhibitions } from "../shared/api/generated/types.gen";
import {
  zExhibitions,
  zExhibitionSummary,
  zUserView,
  zWatcherMessage,
} from "../shared/api/generated/zod.gen";
import { fixtureValue, newMatchSnapshot, type WireSnapshot } from "./protocol-frames";

/** A message of a watcher's socket as it travels. */
export type WireWatcherMessage = z.output<typeof zWatcherMessage>;

/** The match of the exhibition fixtures: White is a Claude model, Black the TD network. */
export const EXHIBITION_ID = "m-01a2a7ee";

/** The exhibition in progress of the fixtures, with the changes a test asks for. */
export function exhibition(
  overrides: Partial<ExhibitionSummary> = {},
): ExhibitionSummary {
  return {
    ...zExhibitionSummary.parse(fixtureValue("exhibition-in-progress")),
    ...overrides,
  };
}

/** A finished exhibition: Black won its 1-point match between Random and Heuristic. */
export function finishedExhibition(
  overrides: Partial<ExhibitionSummary> = {},
): ExhibitionSummary {
  const [, finished] = zExhibitions.parse(fixtureValue("exhibitions-list")).matches;
  if (finished === undefined) {
    throw new Error("The exhibitions fixture has no finished match.");
  }
  return { ...finished, ...overrides };
}

/** The list's body. */
export function exhibitions(...matches: readonly ExhibitionSummary[]): Exhibitions {
  return { matches: [...matches] };
}

/** The welcome of the fixtures: Claude Opus 5.5 as White, TD 1-ply as Black. */
export function welcomeFrame(): WireWatcherMessage {
  return zWatcherMessage.parse(fixtureValue("watcher-welcome"));
}

/** The match's snapshot as REST serves it for the watch view: two bots, at `seq`. */
export function botMatchSnapshot(seq = 1, matchId = EXHIBITION_ID): WireSnapshot {
  const welcome = welcomeFrame();
  if (welcome.type !== "welcome") {
    throw new Error("The welcome fixture is not a welcome.");
  }
  return {
    ...newMatchSnapshot(seq, matchId),
    seats: {
      white: zUserView.parse(welcome.white),
      black: zUserView.parse(welcome.black),
    },
  };
}
