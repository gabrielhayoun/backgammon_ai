import { describe, expect, it } from "vitest";

import { playGraph } from "../../test/play-graphs";
import {
  checkMoveGraph,
  type Destination,
  MoveGraph,
  type MoveGraphEdge,
  type MoveGraphInput,
} from "./move-graph";

function start(id: string) {
  return MoveGraph.start(playGraph(id).graph);
}

/** Writes edges as `from/to` with `*` for a hit, joined by spaces. */
function written(edges: readonly MoveGraphEdge[]): string {
  return edges
    .map((edge) => `${String(edge.from)}/${String(edge.to)}${edge.hit ? "*" : ""}`)
    .join(" ");
}

/** Writes destinations as `to: route | route`, one route per end node. */
function summary(destinations: readonly Destination[]): readonly string[] {
  return destinations.map(
    (destination) =>
      `${String(destination.to)}: ${destination.routes.map((route) => `${written(route.edges)} >${String(route.end)}`).join(" | ")}`,
  );
}

function edgeFrom(walk: MoveGraph<unknown>, from: number, to: number): MoveGraphEdge {
  const edge = walk.node.edges.find(
    (candidate) => candidate.from === from && candidate.to === to,
  );
  if (edge === undefined) {
    throw new Error(`No edge ${String(from)}/${String(to)} here.`);
  }
  return edge;
}

describe("MoveGraph", () => {
  it("starts at the root, with no move walked", () => {
    const walk = start("opening-6-1");

    expect(walk.node.id).toBe(0);
    expect(walk.node.diceLeft).toEqual([6, 1]);
    expect(walk.moves).toEqual([]);
    expect(walk.depth).toBe(0);
    expect(walk.isLeaf).toBe(false);
    expect(walk.playId).toBeNull();
  });

  it("lists the points a checker can leave, highest first", () => {
    expect(start("opening-6-1").sources()).toEqual([24, 13, 8, 6]);
    expect(start("black-bar-enter-with-a-hit").sources()).toEqual([25]);
  });

  it("gives each source's destinations, through one die or several", () => {
    const walk = start("opening-6-1");

    expect(summary(walk.destinations(13))).toEqual(["7: 13/7 >3", "6: 13/7 7/6 >13"]);
    expect(summary(walk.destinations(8))).toEqual(["7: 8/7 >5", "2: 8/2 >4"]);
    expect(walk.destinations(5)).toEqual([]);
  });

  it("keeps one route per node a destination can end in", () => {
    // 13/9*/7 and 13/11/7 put White's checkers on the same points, but only one hits.
    const walk = start("hit-or-not");

    expect(summary(walk.destinations(13))).toEqual([
      "11: 13/11 >2",
      "9: 13/9* >1",
      "7: 13/9* 9/7 >6 | 13/11 11/7 >8",
    ]);
  });

  it("enters from the bar, and chains a checker after it entered", () => {
    expect(summary(start("black-bar-enter-with-a-hit").destinations(25))).toEqual([
      "24: 25/24 >2",
      "21: 25/21* >1",
      "20: 25/21* 21/20 >3 | 25/24 24/20 >4",
    ]);
  });

  it("keeps the first route of routes that end in the same node", () => {
    const walk = start("last-checker-one-or-two-dice");

    // 5/0 and 5/4/0 end in the same node, the leaf: one route is enough.
    expect(summary(walk.destinations(5))).toEqual(["4: 5/4 >1", "0: 5/0 >2"]);
  });

  it("applies an edge, and undoes it back to the node it left", () => {
    const root = start("opening-6-1");
    const after = root.apply(edgeFrom(root, 13, 7));

    expect(after.node.id).toBe(3);
    expect(written(after.moves)).toBe("13/7");
    expect(after.depth).toBe(1);
    expect(after.undo().node.id).toBe(0);
    expect(after.undo().moves).toEqual([]);
    expect(root.undo()).toBe(root);
  });

  it("reaches a leaf and its play id, whatever the order of the moves", () => {
    const root = start("opening-6-1");
    const first = root.follow([edgeFrom(root, 13, 7)]);
    const second = root.follow([edgeFrom(root, 8, 7)]);
    const leafA = first.apply(edgeFrom(first, 8, 7));
    const leafB = second.apply(edgeFrom(second, 13, 7));

    expect(leafA.isLeaf).toBe(true);
    expect(leafA.playId).toBe(5);
    expect(leafB.playId).toBe(5);
    expect(leafA.sources()).toEqual([]);
  });

  it("refuses an edge that does not leave the current node", () => {
    const root = start("opening-6-1");
    const later = root.apply(edgeFrom(root, 13, 7));

    expect(() => root.apply(edgeFrom(later, 7, 6))).toThrow(RangeError);
  });

  it("treats a graph whose root is a leaf as the empty play", () => {
    const walk = start("bar-dance");

    expect(walk.isLeaf).toBe(true);
    expect(walk.playId).toBe(0);
    expect(walk.forcedMoves()).toEqual([]);
  });

  it.each([
    { id: "higher-die-either-but-not-both", forced: "24/18" },
    { id: "maximum-dice-avoid-the-dead-end", forced: "13/8 9/3" },
    { id: "partial-double-three-moves", forced: "13/10 10/7 10/7" },
    { id: "bear-off-doubles", forced: "6/4 4/2 4/2 2/0" },
    { id: "last-checker-one-or-two-dice", forced: "5/0" },
  ])("plays $id by itself: $forced", ({ id, forced }) => {
    const walk = start(id);
    const moves = walk.forcedMoves();

    expect(written(moves)).toBe(forced);
    expect(walk.follow(moves).isLeaf).toBe(true);
  });

  it("forces a single edge even when choices follow it", () => {
    const root = start("black-bar-enter-with-a-hit");
    const entered = root.apply(edgeFrom(root, 25, 21));

    expect(root.forcedMoves()).toEqual([]);
    expect(written(entered.forcedMoves())).toBe("21/20");
  });

  it("forces nothing while two plays remain", () => {
    const root = start("opening-6-1");

    expect(root.forcedMoves()).toEqual([]);
    expect(root.apply(edgeFrom(root, 13, 7)).forcedMoves()).toEqual([]);
  });
});

describe("checkMoveGraph", () => {
  const leaf = { id: 1, diceLeft: [], playId: 0, edges: [] };
  const edge = { from: 13, to: 7, die: 6, hit: false, target: 1 } as const;

  it.each<{ case: string; graph: MoveGraphInput<number>; message: RegExp }>([
    { case: "no node", graph: { nodes: [] }, message: /at least one node/ },
    {
      case: "an id out of place",
      graph: {
        nodes: [
          { id: 0, diceLeft: [6], playId: null, edges: [edge] },
          { ...leaf, id: 2 },
        ],
      },
      message: /node 1 has id 2/,
    },
    {
      case: "an edge back to an earlier node",
      graph: {
        nodes: [
          { id: 0, diceLeft: [6], playId: null, edges: [edge] },
          { id: 1, diceLeft: [], playId: null, edges: [{ ...edge, target: 0 }] },
        ],
      },
      message: /node 1 has an edge to node 0/,
    },
    {
      case: "an edge to a missing node",
      graph: {
        nodes: [
          { id: 0, diceLeft: [6], playId: null, edges: [{ ...edge, target: 4 }] },
        ],
      },
      message: /node 0 has an edge to node 4/,
    },
    {
      case: "a dead end",
      graph: { nodes: [{ id: 0, diceLeft: [6], playId: null, edges: [] }] },
      message: /node 0 has no edge and no play id/,
    },
    {
      case: "a leaf with edges",
      graph: { nodes: [{ id: 0, diceLeft: [6], playId: 3, edges: [edge] }, leaf] },
      message: /node 0 has a play id and edges/,
    },
  ])("refuses $case", ({ graph, message }) => {
    expect(() => {
      checkMoveGraph(graph);
    }).toThrow(message);
  });

  it("accepts every graph of the fixtures", () => {
    expect(() => {
      checkMoveGraph(playGraph("opening-6-6").graph);
    }).not.toThrow();
  });
});
