import fc from "fast-check";
import { describe, expect, it } from "vitest";

import { PLAY_GRAPHS, type PlayGraphFixture } from "../../test/play-graphs";
import { MoveGraph } from "./move-graph";
import {
  inputView,
  moveInput,
  type MoveInputAction,
  type MoveInputState,
  startMoveInput,
} from "./move-input";
import { positionAfter } from "./move-position";

type State = MoveInputState<number>;

const fixtureArb = fc.constantFrom(...PLAY_GRAPHS);
/** The player's picks: each number chooses among what the input offers at that point. */
const picksArb = fc.array(fc.nat(), { minLength: 1, maxLength: 24 });

function nth<T>(items: readonly T[], pick: number): T | undefined {
  return items.length === 0 ? undefined : items[pick % items.length];
}

/**
 * Chooses an action among those the input offers: a choice while choosing, a
 * destination of the selected checker (pressed or dropped), or a movable checker
 * (pressed or dragged).
 */
function offeredAction(state: State, pick: number): MoveInputAction | undefined {
  const view = inputView(state);
  const byPointer = pick % 2 === 1;
  switch (state.kind) {
    case "choosing":
      return { type: "choose", index: pick % state.destination.routes.length };
    case "selected":
    case "dragging": {
      const pip = nth(view.destinations, pick);
      if (pip === undefined) {
        return undefined;
      }
      return state.kind === "dragging"
        ? { type: "drag-end", pip }
        : { type: "press", pip };
    }
    case "idle": {
      const pip = nth(view.sources, pick);
      if (pip === undefined) {
        return undefined;
      }
      return byPointer ? { type: "drag-start", pip } : { type: "press", pip };
    }
  }
}

/** Plays the picks, then keeps taking the first offer, and returns every state seen. */
function drive(fixture: PlayGraphFixture, picks: readonly number[]): readonly State[] {
  const states: State[] = [startMoveInput(fixture.graph)];
  const limit = picks.length + 40;
  for (let step = 0; step < limit; step += 1) {
    const state = states.at(-1);
    const action =
      state === undefined ? undefined : offeredAction(state, picks[step] ?? 0);
    if (state === undefined || action === undefined) {
      break;
    }
    states.push(moveInput(state, action));
  }
  return states;
}

function finalState(states: readonly State[]): State {
  const last = states.at(-1);
  if (last === undefined) {
    throw new Error("A drive has at least its start.");
  }
  return last;
}

describe("move input over the graph fixtures", () => {
  it("every walk ends at a leaf", () => {
    fc.assert(
      fc.property(fixtureArb, picksArb, (fixture, picks) => {
        // Random edges until none is left: the node reached is a leaf.
        let walk = MoveGraph.start(fixture.graph);
        for (const pick of picks) {
          const edge = nth(walk.node.edges, pick);
          walk = edge === undefined ? walk : walk.apply(edge);
        }
        while (!walk.isLeaf) {
          const [edge] = walk.node.edges;
          walk = edge === undefined ? walk : walk.apply(edge);
          expect(edge).toBeDefined();
        }
        expect(walk.playId).not.toBeNull();
        // And the input, driven by what it offers, always gets there.
        expect(finalState(drive(fixture, picks)).walk.isLeaf).toBe(true);
      }),
    );
  });

  it("undo restores the previous node", () => {
    fc.assert(
      fc.property(fixtureArb, picksArb, (fixture, picks) => {
        for (const state of drive(fixture, picks)) {
          const { walk } = state;
          for (const edge of walk.node.edges) {
            const back = walk.apply(edge).undo();
            expect(back.node.id).toBe(walk.node.id);
            expect(back.moves).toEqual(walk.moves);
          }
          if (state.stops.length > 0) {
            const stop = state.stops.at(-1);
            const undone = moveInput(state, { type: "undo" });
            expect(undone.walk.depth).toBe(stop);
            expect(undone.walk.moves).toEqual(walk.moves.slice(0, stop));
          }
        }
      }),
    );
  });

  it("no destination outside the graph is ever offered", () => {
    fc.assert(
      fc.property(fixtureArb, picksArb, (fixture, picks) => {
        for (const state of drive(fixture, picks)) {
          const { walk } = state;
          const starts = new Set(walk.node.edges.map((edge) => edge.from));
          for (const source of inputView(state).sources) {
            expect(starts.has(source)).toBe(true);
            for (const destination of walk.destinations(source)) {
              for (const route of destination.routes) {
                // A route is a path from here: each move leaves the node the previous
                // one reached, and starts where the previous one ended.
                const end = walk.follow(route.edges);
                expect(end.node.id).toBe(route.end);
                expect(route.edges[0]?.from).toBe(source);
                expect(route.edges.at(-1)?.to).toBe(destination.to);
                route.edges.slice(1).forEach((edge, index) => {
                  expect(edge.from).toBe(route.edges[index]?.to);
                });
              }
            }
          }
          const view = inputView(state);
          if (view.selected !== null) {
            const reachable = walk.destinations(view.selected).map((d) => d.to);
            expect(reachable).toEqual(expect.arrayContaining([...view.destinations]));
          }
        }
      }),
    );
  });

  it("every path to a leaf submits that leaf's id, the play the moves make", () => {
    fc.assert(
      fc.property(fixtureArb, picksArb, (fixture, picks) => {
        const { walk } = finalState(drive(fixture, picks));
        const playId = walk.playId;
        const play = fixture.graph.plays.find((candidate) => candidate.id === playId);

        expect(play).toBeDefined();
        // The canonical play of that id puts the checkers where the player put them.
        expect(positionAfter(fixture.position, fixture.roller, walk.moves)).toEqual(
          positionAfter(fixture.position, fixture.roller, play?.moves ?? []),
        );
      }),
    );
  });
});
