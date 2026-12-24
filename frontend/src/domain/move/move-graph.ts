import type { DieValue } from "../board";

/** The pip number of a borne-off checker: a checker that reached it moves no more. */
const OFF = 0;

/**
 * One checker move of a legal-move graph, in the mover's pip numbers (25 is the bar, 0
 * is off), with the die it uses and whether it hits.
 */
export interface GraphMove {
  readonly from: number;
  readonly to: number;
  readonly die: DieValue;
  readonly hit: boolean;
}

/** An edge of the graph: a move, and the node it leads to. */
export interface MoveGraphEdge extends GraphMove {
  readonly target: number;
}

/**
 * A node of the graph: the dice still to play and the moves from here; a leaf has a play
 * id and no move.
 *
 * @typeParam P - The play id's type: the session's branded `PlayId`.
 */
export interface MoveGraphNode<P> {
  readonly id: number;
  readonly diceLeft: readonly DieValue[];
  readonly playId: P | null;
  readonly edges: readonly MoveGraphEdge[];
}

/** A legal-move graph as the server sends it: the root first, in id order (ADR-003). */
export interface MoveGraphInput<P> {
  readonly nodes: readonly MoveGraphNode<P>[];
}

/** One way for a checker to reach a destination: chained edges, and the node it ends in. */
export interface Route {
  readonly edges: readonly MoveGraphEdge[];
  readonly end: number;
}

/** A point a checker can reach, with one route per node it can end in. */
export interface Destination {
  readonly to: number;
  readonly routes: readonly Route[];
}

function fail(message: string): never {
  throw new RangeError(`Invalid legal-move graph: ${message}.`);
}

/**
 * Checks that a graph can be walked: nodes in id order, edges that lead to later nodes,
 * and a node that is a leaf (it has a play id) exactly when it has no edge. With these,
 * every walk ends at a leaf. Whether the moves are legal is the server's business.
 *
 * @param graph - A graph, such as a decision's.
 * @throws RangeError naming the first faulty node.
 */
export function checkMoveGraph<P>(graph: MoveGraphInput<P>): void {
  const { nodes } = graph;
  if (nodes.length === 0) {
    fail("it needs at least one node");
  }
  nodes.forEach((node, index) => {
    if (node.id !== index) {
      fail(`node ${String(index)} has id ${String(node.id)}`);
    }
    const back = node.edges.find(
      (edge) => edge.target <= index || edge.target >= nodes.length,
    );
    if (back !== undefined) {
      fail(`node ${String(index)} has an edge to node ${String(back.target)}`);
    }
    if (node.playId === null && node.edges.length === 0) {
      fail(`node ${String(index)} has no edge and no play id`);
    }
    if (node.playId !== null && node.edges.length > 0) {
      fail(`node ${String(index)} has a play id and edges`);
    }
  });
}

/** What every walk of one graph shares: its nodes, and each node's only leaf. */
interface GraphIndex<P> {
  readonly nodes: readonly MoveGraphNode<P>[];
  /** For each node, the only leaf reachable from it, or `null` when there are several. */
  readonly soleLeaf: readonly (number | null)[];
}

function indexGraph<P>(graph: MoveGraphInput<P>): GraphIndex<P> {
  checkMoveGraph(graph);
  const { nodes } = graph;
  const soleLeaf: (number | null)[] = [];
  // Edges lead to later nodes, so a node's children are known before the node.
  for (const node of [...nodes].reverse()) {
    if (node.playId !== null) {
      soleLeaf[node.id] = node.id;
      continue;
    }
    const leaves = new Set(node.edges.map((edge) => soleLeaf[edge.target] ?? null));
    const [only] = leaves;
    soleLeaf[node.id] = leaves.size === 1 && only !== undefined ? only : null;
  }
  return { nodes, soleLeaf };
}

function sameEdge(a: MoveGraphEdge, b: MoveGraphEdge): boolean {
  return (
    a.from === b.from &&
    a.to === b.to &&
    a.die === b.die &&
    a.hit === b.hit &&
    a.target === b.target
  );
}

/**
 * A walk through the legal-move graph of a roll (ADR-003): where the turn stands, and the
 * moves made to get there. It is immutable: `apply`, `follow` and `undo` return new
 * walks. It only follows edges; it knows no rule of backgammon. The movable checkers are
 * the `from`s of the current node's edges, a destination is where chained edges of one
 * checker lead, a single remaining way forward is forced, and a leaf names the play to
 * submit.
 *
 * @typeParam P - The play id's type, so the session's branded `PlayId` comes back out.
 */
export class MoveGraph<P> {
  /** The moves walked, in order. */
  readonly moves: readonly MoveGraphEdge[];
  readonly #index: GraphIndex<P>;
  /** The nodes visited, from the root to the current node. */
  readonly #path: readonly number[];

  private constructor(
    index: GraphIndex<P>,
    path: readonly number[],
    moves: readonly MoveGraphEdge[],
  ) {
    this.#index = index;
    this.#path = path;
    this.moves = moves;
  }

  /**
   * Starts a walk at the root of a graph.
   *
   * @param graph - The graph of the roll, such as a play decision's.
   * @returns A walk with no move made.
   * @throws RangeError when the graph cannot be walked ({@link checkMoveGraph}).
   */
  static start<P>(graph: MoveGraphInput<P>): MoveGraph<P> {
    return new MoveGraph(indexGraph(graph), [0], []);
  }

  /** The node the walk stands on. */
  get node(): MoveGraphNode<P> {
    return this.#nodeAt(this.#path.at(-1) ?? 0);
  }

  /** How many moves were made. */
  get depth(): number {
    return this.moves.length;
  }

  /** Whether the walk reached a leaf: a whole play, ready to submit. */
  get isLeaf(): boolean {
    return this.node.playId !== null;
  }

  /** The play id of the leaf reached, or `null` before a leaf. */
  get playId(): P | null {
    return this.node.playId;
  }

  /**
   * Lists where a checker can be picked up: the starts of the current node's moves.
   *
   * @returns Pip numbers in the mover's numbering, highest first; none at a leaf.
   */
  sources(): readonly number[] {
    return [...new Set(this.node.edges.map((edge) => edge.from))].sort((a, b) => b - a);
  }

  /**
   * Lists where a checker from one point can go: through one move, or through several
   * moves of the same checker, each starting where the previous one ended (never after
   * bearing off). Routes to one destination that end in the same node are the same play
   * so far, and only the first is kept; routes that end in different nodes (a hit on the
   * way, another die) are all kept, for the player to choose.
   *
   * @param from - A pip number in the mover's numbering.
   * @returns The destinations, highest pip number first; none when nothing moves from
   *   there.
   */
  destinations(from: number): readonly Destination[] {
    const byDestination = new Map<number, Route[]>();
    for (const { to, route } of this.#routesFrom(this.node, from, [])) {
      const kept = byDestination.get(to) ?? [];
      if (!kept.some((other) => other.end === route.end)) {
        byDestination.set(to, [...kept, route]);
      }
    }
    return [...byDestination]
      .map(([to, kept]) => ({ to, routes: kept }))
      .sort((a, b) => b.to - a.to);
  }

  /**
   * Makes one move.
   *
   * @param edge - An edge of the current node (equal by value is enough).
   * @returns The walk one move further.
   * @throws RangeError when the edge does not leave the current node.
   */
  apply(edge: MoveGraphEdge): MoveGraph<P> {
    const found = this.node.edges.find((candidate) => sameEdge(candidate, edge));
    if (found === undefined) {
      throw new RangeError(
        `No move ${String(edge.from)}/${String(edge.to)} with a ${String(edge.die)} leaves node ${String(this.node.id)}.`,
      );
    }
    return new MoveGraph(
      this.#index,
      [...this.#path, found.target],
      [...this.moves, found],
    );
  }

  /**
   * Makes several moves in order.
   *
   * @param edges - A path from the current node.
   * @returns The walk at its end.
   * @throws RangeError when an edge does not leave the node it is applied to.
   */
  follow(edges: readonly MoveGraphEdge[]): MoveGraph<P> {
    return edges.reduce<MoveGraph<P>>((walk, edge) => walk.apply(edge), this);
  }

  /**
   * Takes the last move back.
   *
   * @returns The walk at the previous node; this walk at the root.
   */
  undo(): MoveGraph<P> {
    if (this.moves.length === 0) {
      return this;
    }
    return new MoveGraph(this.#index, this.#path.slice(0, -1), this.moves.slice(0, -1));
  }

  /**
   * Finds the moves that need no choice from here: while the node has a single edge, or
   * a single leaf is reachable from it (several orders of one play), its first edge.
   *
   * @returns The forced moves in order; none when a choice remains or at a leaf.
   */
  forcedMoves(): readonly MoveGraphEdge[] {
    const forced: MoveGraphEdge[] = [];
    let node = this.node;
    while (node.playId === null) {
      const [first] = node.edges;
      const single = node.edges.length === 1 || this.#index.soleLeaf[node.id] !== null;
      if (first === undefined || !single) {
        break;
      }
      forced.push(first);
      node = this.#nodeAt(first.target);
    }
    return forced;
  }

  #nodeAt(id: number): MoveGraphNode<P> {
    const node = this.#index.nodes[id];
    if (node === undefined) {
      throw new RangeError(`The graph has no node ${String(id)}.`);
    }
    return node;
  }

  #routesFrom(
    node: MoveGraphNode<P>,
    from: number,
    before: readonly MoveGraphEdge[],
  ): readonly { readonly to: number; readonly route: Route }[] {
    return node.edges
      .filter((edge) => edge.from === from)
      .flatMap((edge) => {
        const edges = [...before, edge];
        const found = { to: edge.to, route: { edges, end: edge.target } };
        return edge.to === OFF
          ? [found]
          : [found, ...this.#routesFrom(this.#nodeAt(edge.target), edge.to, edges)];
      });
  }
}
