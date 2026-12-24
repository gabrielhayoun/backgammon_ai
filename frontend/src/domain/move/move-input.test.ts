import { describe, expect, it } from "vitest";

import { playGraph } from "../../test/play-graphs";
import {
  inputView,
  moveInput,
  type MoveInputAction,
  type MoveInputState,
  startMoveInput,
} from "./move-input";
import { formatMoves } from "./move-notation";

type State = MoveInputState<number>;

function start(id: string): State {
  return startMoveInput(playGraph(id).graph);
}

function run(state: State, ...actions: readonly MoveInputAction[]): State {
  return actions.reduce(moveInput, state);
}

const press = (pip: number | null): MoveInputAction => ({ type: "press", pip });
const dragStart = (pip: number | null): MoveInputAction => ({
  type: "drag-start",
  pip,
});
const dragEnd = (pip: number | null): MoveInputAction => ({ type: "drag-end", pip });

/** The state in a line: its kind, its source, the moves walked and the undo stops. */
function described(state: State): string {
  const source = state.kind === "idle" ? "" : ` ${String(state.source)}`;
  return `${state.kind}${source} [${formatMoves(state.walk.moves)}] stops ${state.stops.join(",") || "-"}`;
}

describe("startMoveInput", () => {
  it("starts idle at the root when a choice is open", () => {
    const state = start("opening-6-1");

    expect(described(state)).toBe("idle [no move] stops -");
    expect(state.outcome).toBeNull();
  });

  it("plays the forced moves first, and cannot undo them", () => {
    const state = start("maximum-dice-avoid-the-dead-end");

    expect(described(state)).toBe("idle [13/8 9/3] stops -");
    expect(state.outcome).toEqual({ kind: "forced", moves: state.walk.moves });
    expect(state.walk.playId).toBe(0);
    expect(moveInput(state, { type: "undo" })).toBe(state);
  });
});

describe("moveInput", () => {
  it.each<{
    case: string;
    id?: string;
    actions: readonly MoveInputAction[];
    after: string;
  }>([
    {
      case: "press a source",
      actions: [press(13)],
      after: "selected 13 [no move] stops -",
    },
    {
      case: "press it again",
      actions: [press(13), press(13)],
      after: "idle [no move] stops -",
    },
    {
      case: "press a point that cannot move",
      actions: [press(5)],
      after: "idle [no move] stops -",
    },
    {
      case: "press another source",
      actions: [press(13), press(8)],
      after: "selected 8 [no move] stops -",
    },
    {
      case: "press a destination",
      actions: [press(13), press(7)],
      after: "idle [13/7] stops 0",
    },
    {
      case: "press two dice away",
      actions: [press(13), press(6)],
      after: "idle [13/7 7/6] stops 0",
    },
    {
      case: "press neither",
      actions: [press(13), press(20)],
      after: "idle [no move] stops -",
    },
    {
      case: "press the other tray",
      actions: [press(13), press(null)],
      after: "idle [no move] stops -",
    },
    {
      case: "play a whole play",
      actions: [press(13), press(7), press(8), press(7)],
      after: "idle [13/7 8/7] stops 0,1",
    },
    {
      case: "undo the last move",
      actions: [press(13), press(7), press(8), press(7), { type: "undo" }],
      after: "idle [13/7] stops 0",
    },
    {
      case: "undo from a selection",
      actions: [press(13), press(7), press(8), { type: "undo" }],
      after: "idle [no move] stops -",
    },
    {
      case: "cancel a selection",
      actions: [press(13), { type: "cancel" }],
      after: "idle [no move] stops -",
    },
    {
      case: "drag a checker",
      actions: [dragStart(13)],
      after: "dragging 13 [no move] stops -",
    },
    {
      case: "drag a point that cannot move",
      actions: [dragStart(5)],
      after: "idle [no move] stops -",
    },
    {
      case: "drop on a destination",
      actions: [dragStart(13), dragEnd(7)],
      after: "idle [13/7] stops 0",
    },
    {
      case: "drop on the source",
      actions: [dragStart(13), dragEnd(13)],
      after: "selected 13 [no move] stops -",
    },
    {
      case: "drop off the board",
      actions: [dragStart(13), dragEnd(null)],
      after: "idle [no move] stops -",
    },
    {
      case: "drop elsewhere",
      actions: [dragStart(13), dragEnd(20)],
      after: "idle [no move] stops -",
    },
    {
      case: "cancel a drag",
      actions: [dragStart(13), { type: "cancel" }],
      after: "idle [no move] stops -",
    },
    {
      case: "drop without a drag",
      actions: [dragEnd(7)],
      after: "idle [no move] stops -",
    },
    {
      case: "drag from a selection",
      actions: [press(8), dragStart(13), dragEnd(7)],
      after: "idle [13/7] stops 0",
    },
    {
      id: "hit-or-not",
      case: "press a destination with two routes",
      actions: [press(13), press(7)],
      after: "choosing 13 [no move] stops -",
    },
    {
      id: "hit-or-not",
      case: "choose the second route",
      actions: [press(13), press(7), { type: "choose", index: 1 }],
      after: "idle [13/11 11/7] stops 0",
    },
    {
      id: "hit-or-not",
      case: "choose a route that is not offered",
      actions: [press(13), press(7), { type: "choose", index: 2 }],
      after: "choosing 13 [no move] stops -",
    },
    {
      id: "hit-or-not",
      case: "cancel a choice",
      actions: [press(13), press(7), { type: "cancel" }],
      after: "selected 13 [no move] stops -",
    },
    {
      id: "hit-or-not",
      case: "press during a choice",
      actions: [press(13), press(7), press(6)],
      after: "selected 6 [no move] stops -",
    },
    {
      id: "hit-or-not",
      case: "drag during a choice",
      actions: [press(13), press(7), dragStart(6)],
      after: "dragging 6 [no move] stops -",
    },
    {
      id: "hit-or-not",
      case: "drop on a destination with two routes",
      actions: [dragStart(13), dragEnd(7)],
      after: "choosing 13 [no move] stops -",
    },
    {
      case: "choose without a choice",
      actions: [press(13), { type: "choose", index: 0 }],
      after: "selected 13 [no move] stops -",
    },
    {
      id: "black-bar-enter-with-a-hit",
      case: "move, then the forced rest",
      actions: [press(25), press(21)],
      after: "idle [bar/21* 21/20] stops 0",
    },
    {
      id: "black-bar-enter-with-a-hit",
      case: "undo a move and its forced rest",
      actions: [press(25), press(21), { type: "undo" }],
      after: "idle [no move] stops -",
    },
    {
      case: "walk typed moves",
      actions: [press(13), { type: "walk", edges: [] }],
      after: "selected 13 [no move] stops -",
    },
  ])("$case", ({ id = "opening-6-1", actions, after }) => {
    expect(described(run(start(id), ...actions))).toBe(after);
  });

  it("walks a resolved path, then plays what is forced", () => {
    const state = start("black-bar-enter-with-a-hit");
    const [entry] = state.walk.node.edges;

    const after = moveInput(state, {
      type: "walk",
      edges: entry === undefined ? [] : [entry],
    });

    expect(described(after)).toBe("idle [bar/21* 21/20] stops 0");
    expect(after.outcome).toMatchObject({ kind: "moved" });
  });

  it("ignores a path that does not start where the walk stands", () => {
    const state = run(start("opening-6-1"), press(13), press(7));
    const stale = start("opening-6-1").walk.node.edges;

    expect(moveInput(state, { type: "walk", edges: stale })).toBe(state);
  });

  it("returns the same state for actions that change nothing", () => {
    const idle = start("opening-6-1");

    expect(moveInput(idle, { type: "cancel" })).toBe(idle);
    expect(moveInput(idle, { type: "undo" })).toBe(idle);
    expect(moveInput(idle, { type: "choose", index: 0 })).toBe(idle);
  });

  it.each<{ case: string; actions: readonly MoveInputAction[]; outcome: unknown }>([
    {
      case: "a selection",
      actions: [press(13)],
      outcome: { kind: "selected", source: 13, destinations: [7, 6] },
    },
    {
      case: "a deselection",
      actions: [press(13), press(13)],
      outcome: { kind: "deselected" },
    },
    {
      case: "a refused press",
      actions: [press(5)],
      outcome: { kind: "not-movable", pip: 5 },
    },
    {
      case: "a press off the destinations",
      actions: [press(13), press(20)],
      outcome: { kind: "not-a-destination", pip: 20 },
    },
    {
      case: "a drop off the board",
      actions: [dragStart(13), dragEnd(null)],
      outcome: { kind: "deselected" },
    },
    {
      case: "a refused drag",
      actions: [dragStart(5)],
      outcome: { kind: "not-movable", pip: 5 },
    },
  ])("says what happened: $case", ({ actions, outcome }) => {
    expect(run(start("opening-6-1"), ...actions).outcome).toEqual(outcome);
  });

  it("says what moved, what was forced and what was undone", () => {
    const moved = run(start("black-bar-enter-with-a-hit"), press(25), press(21));
    const undone = moveInput(moved, { type: "undo" });
    const outcome = moved.outcome?.kind === "moved" ? moved.outcome : null;

    expect(formatMoves(outcome?.moves ?? [])).toBe("bar/21*");
    expect(formatMoves(outcome?.forced ?? [])).toBe("21/20");
    expect(
      undone.outcome?.kind === "undone" ? formatMoves(undone.outcome.moves) : "",
    ).toBe("bar/21* 21/20");
  });

  it("asks which way to go when routes end differently", () => {
    const state = run(start("hit-or-not"), press(13), press(7));

    expect(state.outcome).toEqual({ kind: "choose", source: 13, to: 7 });
    expect(state.kind === "choosing" ? state.destination.routes.length : 0).toBe(2);
  });
});

describe("inputView", () => {
  it.each<{ case: string; actions: readonly MoveInputAction[]; view: unknown }>([
    {
      case: "idle",
      actions: [],
      view: { sources: [24, 13, 8, 6], selected: null, destinations: [] },
    },
    {
      case: "selected",
      actions: [press(13)],
      view: { sources: [24, 13, 8, 6], selected: 13, destinations: [7, 6] },
    },
    {
      case: "dragging",
      actions: [dragStart(8)],
      view: { sources: [24, 13, 8, 6], selected: 8, destinations: [7, 2] },
    },
    {
      case: "at a leaf",
      actions: [press(13), press(7), press(8), press(7)],
      view: { sources: [], selected: null, destinations: [] },
    },
  ])(
    "shows the sources, the selection and its destinations: $case",
    ({ actions, view }) => {
      expect(inputView(run(start("opening-6-1"), ...actions))).toEqual(view);
    },
  );

  it("shows the destination being chosen", () => {
    const view = inputView(run(start("hit-or-not"), press(13), press(7)));

    expect(view).toMatchObject({ selected: 13, destinations: [7] });
  });
});
