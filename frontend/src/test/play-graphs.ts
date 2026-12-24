/**
 * The legal-move graphs of `contracts/fixtures/play-graphs.json` (BG-10), read with the
 * generated schema and mapped as the session maps a decision's graph, so tests walk the
 * graphs the server really sends, from the positions they belong to.
 */

import { z } from "zod";

import {
  createBoardPosition,
  type BoardPosition,
  type DieValue,
  type Side,
} from "../domain/board";
import { RAW_PLAY_GRAPH_FIXTURES } from "../fixtures/play-graph-fixtures";
import {
  zCheckerCounts,
  zDieFace,
  zPlayGraphView,
} from "../shared/api/generated/zod.gen";
import { type PlayGraph, toPlayGraph } from "../shared/match";

const PLAY_GRAPH_FILE = z.object({
  format: z.literal("backgammon-board-fixtures"),
  version: z.literal(1),
  fixtures: z
    .array(
      z.object({
        id: z.string().min(1),
        description: z.string().min(1),
        checkers: zCheckerCounts,
        dice: z.object({
          roller: z.enum(["white", "black"]),
          values: z.tuple([zDieFace, zDieFace]),
        }),
        position_id: z.string().min(1),
        graph: zPlayGraphView,
      }),
    )
    .min(1),
});

/** One graph fixture: a position, the roll of the side to move, and its graph. */
export interface PlayGraphFixture {
  readonly id: string;
  readonly description: string;
  /** The position before the roll is played. */
  readonly position: BoardPosition;
  /** The side to move, whose numbering the graph's moves use. */
  readonly roller: Side;
  readonly dice: readonly [DieValue, DieValue];
  readonly positionId: string;
  /** The graph, as `toPlayGraph` maps a decision's graph. */
  readonly graph: PlayGraph;
  /** The graph exactly as it travels, for frames sent to the room. */
  readonly wireGraph: z.output<typeof zPlayGraphView>;
  /** The position exactly as it travels. */
  readonly wireBoard: z.output<typeof zCheckerCounts>;
}

function loadPlayGraphs(): readonly PlayGraphFixture[] {
  const file = PLAY_GRAPH_FILE.parse(RAW_PLAY_GRAPH_FIXTURES);
  return file.fixtures.map((fixture) => ({
    id: fixture.id,
    description: fixture.description,
    position: createBoardPosition(fixture.checkers),
    roller: fixture.dice.roller,
    dice: fixture.dice.values,
    positionId: fixture.position_id,
    graph: toPlayGraph(fixture.graph),
    wireGraph: fixture.graph,
    wireBoard: fixture.checkers,
  }));
}

/** Every graph fixture, in file order. Importing this fails loudly on a bad file. */
export const PLAY_GRAPHS: readonly PlayGraphFixture[] = loadPlayGraphs();

/**
 * Finds a graph fixture.
 *
 * @param id - Its id, such as `opening-6-1`.
 * @returns The fixture.
 * @throws Error when no fixture has that id.
 */
export function playGraph(id: string): PlayGraphFixture {
  const fixture = PLAY_GRAPHS.find((candidate) => candidate.id === id);
  if (fixture === undefined) {
    throw new Error(`No play-graph fixture is named ${id}.`);
  }
  return fixture;
}
