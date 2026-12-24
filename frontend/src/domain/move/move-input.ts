import {
  type Destination,
  MoveGraph,
  type MoveGraphEdge,
  type MoveGraphInput,
} from "./move-graph";

/** What the last action did, for the live region (the words live in the room). */
export type InputOutcome =
  /** The client played moves that needed no choice, at the start of the turn. */
  | { readonly kind: "forced"; readonly moves: readonly MoveGraphEdge[] }
  /** A checker was picked up; these are its destinations, highest first. */
  | {
      readonly kind: "selected";
      readonly source: number;
      readonly destinations: readonly number[];
    }
  /** The checker was put back. */
  | { readonly kind: "deselected" }
  /** The player's moves, then the forced moves that followed them. */
  | {
      readonly kind: "moved";
      readonly moves: readonly MoveGraphEdge[];
      readonly forced: readonly MoveGraphEdge[];
    }
  /** The destination can be reached in ways that end differently: one must be chosen. */
  | { readonly kind: "choose"; readonly source: number; readonly to: number }
  /** These moves were taken back. */
  | { readonly kind: "undone"; readonly moves: readonly MoveGraphEdge[] }
  /** Nothing can move from there (`null`: a target the mover never uses). */
  | { readonly kind: "not-movable"; readonly pip: number | null }
  /** The selected checker cannot go there; it was put back. */
  | { readonly kind: "not-a-destination"; readonly pip: number | null };

interface InputBase<P> {
  /** Where the turn stands. */
  readonly walk: MoveGraph<P>;
  /** The walk's depth before each of the player's moves: where undo goes back to. */
  readonly stops: readonly number[];
  readonly outcome: InputOutcome | null;
}

/**
 * The move input of one play decision (Y225, TY106): `idle`, a checker `selected` (by a
 * press) or `dragging` (by a pointer), or `choosing` between routes that end
 * differently. Every state carries the walk, so the board shows it whatever the input
 * does. Pip numbers are the mover's.
 *
 * @typeParam P - The play id's type.
 */
export type MoveInputState<P> =
  | (InputBase<P> & { readonly kind: "idle" })
  | (InputBase<P> & { readonly kind: "selected"; readonly source: number })
  | (InputBase<P> & { readonly kind: "dragging"; readonly source: number })
  | (InputBase<P> & {
      readonly kind: "choosing";
      readonly source: number;
      readonly destination: Destination;
    });

/**
 * What the player did. Targets reach the reducer as the mover's pip numbers, `null` for
 * a target the mover never uses (the other side's tray) or a drop off the board.
 */
export type MoveInputAction =
  /** A click, a tap, or Enter or Space on a target. */
  | { readonly type: "press"; readonly pip: number | null }
  /** A pointer started dragging the checker of a target. */
  | { readonly type: "drag-start"; readonly pip: number | null }
  /** The drag ended over a target, or off the board. */
  | { readonly type: "drag-end"; readonly pip: number | null }
  /** One of the routes offered by `choosing`, by its index. */
  | { readonly type: "choose"; readonly index: number }
  /** Escape: put the checker back, or leave the choice. */
  | { readonly type: "cancel" }
  | { readonly type: "undo" }
  /** Follow a path resolved from typed notation. */
  | { readonly type: "walk"; readonly edges: readonly MoveGraphEdge[] };

type Selecting<P> = Extract<
  MoveInputState<P>,
  { readonly kind: "selected" | "dragging" }
>;

function base<P>(state: MoveInputState<P>): InputBase<P> {
  return { walk: state.walk, stops: state.stops, outcome: state.outcome };
}

function idle<P>(
  state: MoveInputState<P>,
  outcome: InputOutcome | null,
): MoveInputState<P> {
  return { ...base(state), kind: "idle", outcome };
}

function destinationsOf<P>(walk: MoveGraph<P>, source: number): readonly number[] {
  return walk.destinations(source).map((destination) => destination.to);
}

function pick<P>(
  state: MoveInputState<P>,
  kind: "selected" | "dragging",
  source: number,
): MoveInputState<P> {
  return {
    ...base(state),
    kind,
    source,
    outcome: {
      kind: "selected",
      source,
      destinations: destinationsOf(state.walk, source),
    },
  };
}

function isSource<P>(walk: MoveGraph<P>, pip: number | null): pip is number {
  return pip !== null && walk.sources().includes(pip);
}

/** Makes the player's moves, then the forced ones, and remembers where undo returns. */
function move<P>(
  state: MoveInputState<P>,
  moves: readonly MoveGraphEdge[],
): MoveInputState<P> {
  const moved = state.walk.follow(moves);
  const forced = moved.forcedMoves();
  return {
    kind: "idle",
    walk: moved.follow(forced),
    stops: [...state.stops, state.walk.depth],
    outcome: { kind: "moved", moves, forced },
  };
}

/** Goes to a destination of the selected checker, or asks which way when it matters. */
function moveTo<P>(state: Selecting<P>, destination: Destination): MoveInputState<P> {
  const [route, ...others] = destination.routes;
  if (route !== undefined && others.length === 0) {
    return move(state, route.edges);
  }
  return {
    ...base(state),
    kind: "choosing",
    source: state.source,
    destination,
    outcome: { kind: "choose", source: state.source, to: destination.to },
  };
}

function findDestination<P>(
  state: Selecting<P>,
  pip: number | null,
): Destination | undefined {
  return state.walk
    .destinations(state.source)
    .find((destination) => destination.to === pip);
}

function press<P>(state: MoveInputState<P>, pip: number | null): MoveInputState<P> {
  switch (state.kind) {
    case "idle":
      return isSource(state.walk, pip)
        ? pick(state, "selected", pip)
        : idle(state, { kind: "not-movable", pip });
    case "selected":
    case "dragging": {
      if (pip === state.source) {
        return idle(state, { kind: "deselected" });
      }
      const destination = findDestination(state, pip);
      if (destination !== undefined) {
        return moveTo(state, destination);
      }
      return isSource(state.walk, pip)
        ? pick(state, "selected", pip)
        : idle(state, { kind: "not-a-destination", pip });
    }
    case "choosing":
      return press(leaveChoice(state), pip);
  }
}

function dragStart<P>(state: MoveInputState<P>, pip: number | null): MoveInputState<P> {
  if (state.kind === "choosing") {
    return dragStart(leaveChoice(state), pip);
  }
  return isSource(state.walk, pip)
    ? pick(state, "dragging", pip)
    : { ...state, outcome: { kind: "not-movable", pip } };
}

function dragEnd<P>(state: MoveInputState<P>, pip: number | null): MoveInputState<P> {
  if (state.kind !== "dragging") {
    return state;
  }
  if (pip === state.source) {
    return pick(state, "selected", pip);
  }
  const destination = findDestination(state, pip);
  if (destination !== undefined) {
    return moveTo(state, destination);
  }
  return idle(
    state,
    pip === null ? { kind: "deselected" } : { kind: "not-a-destination", pip },
  );
}

function leaveChoice<P>(
  state: Extract<MoveInputState<P>, { readonly kind: "choosing" }>,
): MoveInputState<P> {
  return pick(state, "selected", state.source);
}

function cancel<P>(state: MoveInputState<P>): MoveInputState<P> {
  switch (state.kind) {
    case "idle":
      return state;
    case "selected":
    case "dragging":
      return idle(state, { kind: "deselected" });
    case "choosing":
      return leaveChoice(state);
  }
}

function undo<P>(state: MoveInputState<P>): MoveInputState<P> {
  const stop = state.stops.at(-1);
  if (stop === undefined) {
    return state;
  }
  let walk = state.walk;
  while (walk.depth > stop) {
    walk = walk.undo();
  }
  return {
    kind: "idle",
    walk,
    stops: state.stops.slice(0, -1),
    outcome: { kind: "undone", moves: state.walk.moves.slice(stop) },
  };
}

function walkPath<P>(
  state: MoveInputState<P>,
  edges: readonly MoveGraphEdge[],
): MoveInputState<P> {
  if (edges.length === 0) {
    return state;
  }
  try {
    return move(state, edges);
  } catch (error) {
    // A path resolved against an older walk: nothing to do.
    if (error instanceof RangeError) {
      return state;
    }
    throw error;
  }
}

/**
 * Starts the input of a play decision: at the root, with the forced moves played.
 *
 * @param graph - The decision's legal-move graph.
 * @returns The `idle` state; its outcome lists the forced moves, if any.
 * @throws RangeError when the graph cannot be walked.
 */
export function startMoveInput<P>(graph: MoveGraphInput<P>): MoveInputState<P> {
  const root = MoveGraph.start(graph);
  const forced = root.forcedMoves();
  return {
    kind: "idle",
    walk: root.follow(forced),
    stops: [],
    outcome: forced.length > 0 ? { kind: "forced", moves: forced } : null,
  };
}

/**
 * The move input's reducer (TY715): pure, and exhaustive over the states and actions
 * (TY400). It only follows the graph's edges (ADR-003). An action that changes nothing
 * returns the same state.
 *
 * @param state - The current state.
 * @param action - What the player did.
 * @returns The next state.
 */
export function moveInput<P>(
  state: MoveInputState<P>,
  action: MoveInputAction,
): MoveInputState<P> {
  switch (action.type) {
    case "press":
      return press(state, action.pip);
    case "drag-start":
      return dragStart(state, action.pip);
    case "drag-end":
      return dragEnd(state, action.pip);
    case "choose": {
      const route =
        state.kind === "choosing" ? state.destination.routes[action.index] : undefined;
      return route === undefined ? state : move(state, route.edges);
    }
    case "cancel":
      return cancel(state);
    case "undo":
      return undo(state);
    case "walk":
      return walkPath(state, action.edges);
  }
}

/** What the board shows of the input: its sources, the selection and its destinations. */
export interface InputView {
  readonly sources: readonly number[];
  readonly selected: number | null;
  readonly destinations: readonly number[];
}

/**
 * Reads what the board shows of an input state.
 *
 * @param state - The move input.
 * @returns The movable checkers' points, the selected one and where it can go, as pip
 *   numbers of the mover's.
 */
export function inputView<P>(state: MoveInputState<P>): InputView {
  const sources = state.walk.sources();
  switch (state.kind) {
    case "idle":
      return { sources, selected: null, destinations: [] };
    case "selected":
    case "dragging":
      return {
        sources,
        selected: state.source,
        destinations: destinationsOf(state.walk, state.source),
      };
    case "choosing":
      return { sources, selected: state.source, destinations: [state.destination.to] };
  }
}
