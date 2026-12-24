import fc from "fast-check";
import { describe, expect, it } from "vitest";

import {
  type FrameMarks,
  indexOfFrame,
  moveThrough,
  type ReplayCommand,
} from "./replay-navigation";

const marksArb: fc.Arbitrary<readonly FrameMarks[]> = fc.array(
  fc.record({ startsGame: fc.boolean(), endsTurn: fc.boolean() }),
  { minLength: 1, maxLength: 60 },
);

const unitArb = fc.constantFrom("event" as const, "turn" as const, "game" as const);

const commandArb: fc.Arbitrary<ReplayCommand> = fc.oneof(
  fc.constant<ReplayCommand>({ kind: "start" }),
  fc.constant<ReplayCommand>({ kind: "end" }),
  fc.record({
    kind: fc.constant("step" as const),
    unit: unitArb,
    direction: fc.constantFrom("back" as const, "forward" as const),
  }),
);

const positionArb = marksArb.chain((marks) =>
  fc.record({
    marks: fc.constant(marks),
    index: fc.integer({ min: 0, max: marks.length - 1 }),
  }),
);

describe("moveThrough (properties)", () => {
  it("always lands on a frame of the replay", () => {
    fc.assert(
      fc.property(positionArb, commandArb, ({ marks, index }, command) => {
        const next = moveThrough(marks, index, command);

        expect(Number.isInteger(next)).toBe(true);
        expect(next).toBeGreaterThanOrEqual(0);
        expect(next).toBeLessThan(marks.length);
      }),
    );
  });

  it("goes forward when it goes forward, and back when it goes back", () => {
    fc.assert(
      fc.property(positionArb, unitArb, ({ marks, index }, unit) => {
        const forward = moveThrough(marks, index, {
          kind: "step",
          unit,
          direction: "forward",
        });
        const back = moveThrough(marks, index, {
          kind: "step",
          unit,
          direction: "back",
        });

        expect(forward > index || index === marks.length - 1).toBe(true);
        expect(back < index || index === 0).toBe(true);
      }),
    );
  });

  it("stops forward turns and games on a frame that carries the mark, or the end", () => {
    fc.assert(
      fc.property(positionArb, ({ marks, index }) => {
        const turn = moveThrough(marks, index, {
          kind: "step",
          unit: "turn",
          direction: "forward",
        });
        const game = moveThrough(marks, index, {
          kind: "step",
          unit: "game",
          direction: "forward",
        });

        expect(marks[turn]?.endsTurn === true || turn === marks.length - 1).toBe(true);
        expect(marks[game]?.startsGame === true || game === marks.length - 1).toBe(
          true,
        );
      }),
    );
  });

  it("skips no marked frame, forward or back", () => {
    fc.assert(
      fc.property(positionArb, ({ marks, index }) => {
        const forward = moveThrough(marks, index, {
          kind: "step",
          unit: "turn",
          direction: "forward",
        });
        const back = moveThrough(marks, index, {
          kind: "step",
          unit: "turn",
          direction: "back",
        });

        expect(marks.slice(index + 1, forward).some((mark) => mark.endsTurn)).toBe(
          false,
        );
        expect(marks.slice(back + 1, index).some((mark) => mark.endsTurn)).toBe(false);
      }),
    );
  });

  it("reaches the start and the end from anywhere", () => {
    fc.assert(
      fc.property(positionArb, ({ marks, index }) => {
        expect(moveThrough(marks, index, { kind: "start" })).toBe(0);
        expect(moveThrough(marks, index, { kind: "end" })).toBe(marks.length - 1);
      }),
    );
  });
});

describe("indexOfFrame (properties)", () => {
  it("is always an index of the replay", () => {
    fc.assert(
      fc.property(
        fc.option(fc.integer({ min: -50, max: 500 }), { nil: null }),
        fc.integer({ min: 1, max: 300 }),
        (frame, count) => {
          const index = indexOfFrame(frame, count);

          expect(index).toBeGreaterThanOrEqual(0);
          expect(index).toBeLessThan(count);
        },
      ),
    );
  });
});
