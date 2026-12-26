/**
 * The words of the landing page (BG-76): the statement of what the project is, the hero's
 * text alternative, and the outside links. The bots' names are the recording's, never the
 * sources'.
 *
 * @packageDocumentation
 */

import type { Replay } from "../../shared/match";

/** The project's repository. */
export const REPOSITORY_URL = "https://github.com/gabrielhayoun/backgammon_ai";

/**
 * The documentation: the knowledge base in the repository, where the site's pages are
 * written, until the site itself is published (spec BG-76, Q008).
 */
export const DOCS_URL = `${REPOSITORY_URL}/tree/main/.knowledge`;

/** The page's heading. */
export const LANDING_TITLE = "Backgammon, against AIs that learned to play";

/** What the project is, in two short paragraphs. */
export const LANDING_STATEMENT: readonly string[] = [
  "A complete backgammon game: a rules engine and a server that decide what is legal, bots from a random mover to a neural network that taught itself by self-play, and an arena where AIs play each other.",
  "You play as a guest, with nothing to sign up for, against a bot or with a friend on one device.",
];

/**
 * The hero's text alternative: what the board is, said once, in words (WCAG 1.1.1). It is
 * the figure's name, and it does not change while the replay plays, so nothing is
 * announced.
 *
 * @param replay - The recording, or `null` while it loads.
 * @param failed - Whether the recording could not be loaded.
 * @returns A sentence or two.
 */
export function describeHero(replay: Replay | null, failed: boolean): string {
  if (failed) {
    return "A backgammon board. The recorded game that it replays could not be loaded: the rest of the page works.";
  }
  if (replay === null) {
    return "A backgammon board, set up for a recorded game between two bots, which starts as soon as it has loaded.";
  }
  const { white, black } = replay.seats;
  return `A recorded game of backgammon between ${white.displayName} (White) and ${black.displayName} (Black), replayed on a loop. Use the button below to pause it.`;
}
