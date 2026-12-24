import { describe, expect, it } from "vitest";

import {
  canMoveThrough,
  type FrameMarks,
  frameOfIndex,
  indexOfFrame,
  moveThrough,
  type ReplayCommand,
} from "./replay-navigation";

const PLAIN: FrameMarks = { startsGame: false, endsTurn: false };
const GAME: FrameMarks = { startsGame: true, endsTurn: false };
const TURN: FrameMarks = { startsGame: false, endsTurn: true };

/**
 * Two games of a match, as the events mark them (Alice's recorded match, shortened):
 *
 * ```text
 * index: 0        1     2     3     4     5     6        7     8     9
 * event: created  start roll  play  roll  play  won      start roll  play
 * mark:  -        game  -     turn  -     turn  -        game  -     turn
 * ```
 */
const MARKS: readonly FrameMarks[] = [
  PLAIN,
  GAME,
  PLAIN,
  TURN,
  PLAIN,
  TURN,
  PLAIN,
  GAME,
  PLAIN,
  TURN,
];

const step = (
  unit: "event" | "turn" | "game",
  direction: "back" | "forward",
): ReplayCommand => ({ kind: "step", unit, direction });

describe("moveThrough", () => {
  it.each([
    { command: step("event", "forward"), from: 4, to: 5 },
    { command: step("event", "forward"), from: 9, to: 9 },
    { command: step("event", "back"), from: 4, to: 3 },
    { command: step("event", "back"), from: 0, to: 0 },
    // A turn is over at its play: forward goes to the next play, from any frame of it.
    { command: step("turn", "forward"), from: 0, to: 3 },
    { command: step("turn", "forward"), from: 2, to: 3 },
    { command: step("turn", "forward"), from: 3, to: 5 },
    { command: step("turn", "forward"), from: 5, to: 9 },
    { command: step("turn", "forward"), from: 9, to: 9 },
    // Back goes to the play before the frame, the very start when there is none.
    { command: step("turn", "back"), from: 5, to: 3 },
    { command: step("turn", "back"), from: 4, to: 3 },
    { command: step("turn", "back"), from: 3, to: 0 },
    { command: step("turn", "back"), from: 2, to: 0 },
    { command: step("turn", "back"), from: 7, to: 5 },
    // A game starts at its game_started event.
    { command: step("game", "forward"), from: 0, to: 1 },
    { command: step("game", "forward"), from: 1, to: 7 },
    { command: step("game", "forward"), from: 4, to: 7 },
    { command: step("game", "forward"), from: 7, to: 9 },
    { command: step("game", "back"), from: 9, to: 7 },
    { command: step("game", "back"), from: 7, to: 1 },
    { command: step("game", "back"), from: 4, to: 1 },
    { command: step("game", "back"), from: 1, to: 0 },
    { command: { kind: "start" }, from: 6, to: 0 },
    { command: { kind: "end" }, from: 6, to: 9 },
  ] as const)("$command.kind $command.direction from $from reaches $to", (c) => {
    expect(moveThrough(MARKS, c.from, c.command)).toBe(c.to);
  });

  it("stays put in a replay of one frame, whatever the command", () => {
    const one = [PLAIN];

    for (const command of [
      { kind: "start" },
      { kind: "end" },
      step("event", "forward"),
      step("turn", "back"),
      step("game", "forward"),
    ] as const) {
      expect(moveThrough(one, 0, command)).toBe(0);
    }
  });

  it("has nowhere to go in a replay without frames", () => {
    expect(moveThrough([], 0, { kind: "end" })).toBe(0);
    expect(moveThrough([], 0, step("event", "forward"))).toBe(0);
  });

  it("treats an index outside the replay as the nearest end", () => {
    expect(moveThrough(MARKS, 99, step("event", "back"))).toBe(8);
    expect(moveThrough(MARKS, -4, step("event", "forward"))).toBe(1);
  });
});

describe("canMoveThrough", () => {
  it("is false exactly where the command would not move", () => {
    expect(canMoveThrough(MARKS, 0, step("event", "back"))).toBe(false);
    expect(canMoveThrough(MARKS, 0, { kind: "start" })).toBe(false);
    expect(canMoveThrough(MARKS, 9, step("turn", "forward"))).toBe(false);
    expect(canMoveThrough(MARKS, 9, { kind: "end" })).toBe(false);
    expect(canMoveThrough(MARKS, 4, step("game", "forward"))).toBe(true);
    expect(canMoveThrough(MARKS, 4, { kind: "start" })).toBe(true);
  });
});

describe("indexOfFrame and frameOfIndex", () => {
  it.each([
    { frame: 1, count: 10, index: 0 },
    { frame: 10, count: 10, index: 9 },
    { frame: 12, count: 10, index: 9 },
    { frame: 0, count: 10, index: 0 },
    { frame: -3, count: 10, index: 0 },
    { frame: null, count: 10, index: 0 },
    { frame: 5, count: 0, index: 0 },
  ])("reads frame $frame of $count as index $index", ({ frame, count, index }) => {
    expect(indexOfFrame(frame, count)).toBe(index);
  });

  it("numbers frames from 1, as the server's seq", () => {
    expect(frameOfIndex(0)).toBe(1);
    expect(frameOfIndex(22)).toBe(23);
  });
});
