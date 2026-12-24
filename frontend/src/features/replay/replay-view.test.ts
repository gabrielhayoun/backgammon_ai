import { describe, expect, it } from "vitest";

import { countPips } from "../../domain/board";
import { OPENING_VIEW } from "../../shared/board";
import { type MatchEvent, type ReplayFrame, toReplayFrame } from "../../shared/match";
import { FINISHED_REPLAY } from "../../test/replay-fixtures";
import { ApiError } from "../../shared/api";
import {
  announcement,
  boardViewOfFrame,
  describeReplayError,
  marksOf,
  positionOfFrame,
  scrollOffset,
} from "./replay-view";

const FRAMES = FINISHED_REPLAY.frames.map(toReplayFrame);

function frame(seq: number): ReplayFrame {
  const found = FRAMES[seq - 1];
  if (found === undefined) {
    throw new Error(`The recorded match has no frame ${String(seq)}.`);
  }
  return found;
}

describe("marksOf", () => {
  it.each<{ readonly event: MatchEvent; readonly marks: string }>([
    {
      event: {
        type: "game_started",
        number: 1,
        score: { white: 0, black: 0 },
        crawford: "none",
      },
      marks: "game",
    },
    { event: { type: "play_made", side: "white", moves: [] }, marks: "turn" },
    { event: { type: "turn_passed", side: "black" }, marks: "turn" },
    { event: { type: "dice_rolled", side: "black", dice: [6, 1] }, marks: "none" },
    { event: { type: "cube_offered", side: "white" }, marks: "none" },
    {
      event: { type: "game_won", winner: "white", level: "single", points: 1 },
      marks: "none",
    },
    { event: { type: "match_won", winner: "white" }, marks: "none" },
  ])("marks $event.type as $marks", ({ event, marks }) => {
    expect(marksOf(event)).toEqual({
      startsGame: marks === "game",
      endsTurn: marks === "turn",
    });
  });
});

describe("the recorded match, mark by mark", () => {
  it("has its two games starting where game_started says, and plays ending its turns", () => {
    const marks = FRAMES.map((entry) => marksOf(entry.event));

    expect(
      marks.flatMap((mark, index) => (mark.startsGame ? [index + 1] : [])),
    ).toEqual([3, 15]);
    expect(marks.flatMap((mark, index) => (mark.endsTurn ? [index + 1] : []))).toEqual([
      5, 11, 17, 19,
    ]);
  });
});

describe("boardViewOfFrame", () => {
  it("draws the frame's position, dice and cube", () => {
    const view = boardViewOfFrame(frame(8));

    expect(view.dice).toEqual({ kind: "rolled", roller: "black", values: [5, 2] });
    expect(view.cube).toEqual({ value: 2, owner: "white" });
    expect(view.position).toBe(frame(8).state.game?.position);
  });

  it("draws the opening set-up, with no dice, where the match has no game yet", () => {
    expect(frame(1).state.game).toBeNull();
    expect(boardViewOfFrame(frame(1))).toBe(OPENING_VIEW);
  });
});

describe("positionOfFrame", () => {
  it("is the frame's position", () => {
    const position = frame(8).state.game?.position;

    expect(position).toBeDefined();
    expect(positionOfFrame(frame(8))).toBe(position);
  });

  it("is the opening position where the frame has no game", () => {
    expect(countPips(positionOfFrame(frame(1)), "white")).toBe(167);
  });
});

describe("announcement", () => {
  it("numbers the event, and says what happened", () => {
    expect(announcement(frame(1), 23)).toBe("Event 1 of 23: The match was created.");
    expect(announcement(frame(5), 23)).toBe("Event 5 of 23: White played 13/7 8/7.");
    expect(announcement(frame(23), 23)).toBe("Event 23 of 23: Black wins the match.");
  });
});

describe("describeReplayError", () => {
  it.each([
    {
      failure: { kind: "refused", code: "FORBIDDEN", message: "" },
      text: /not played in this browser/,
      retry: false,
    },
    {
      failure: { kind: "refused", code: "NOT_FOUND", message: "" },
      text: /No such match/,
      retry: false,
    },
    {
      failure: { kind: "unreachable" },
      text: /Can't reach the server/,
      retry: true,
    },
    {
      failure: { kind: "invalid-response" },
      text: /can't read/,
      retry: true,
    },
    {
      failure: { kind: "refused", code: "INTERNAL_ERROR", message: "" },
      text: /ran into a problem/,
      retry: true,
    },
  ] as const)("explains $failure.kind $failure.code", ({ failure, text, retry }) => {
    const described = describeReplayError(new ApiError(failure));

    expect(described.text).toMatch(text);
    expect(described.retry).toBe(retry);
  });

  it("explains a failure that is not an API error", () => {
    expect(describeReplayError(new TypeError("boom"))).toEqual({
      text: "The page ran into a problem while opening the replay.",
      retry: true,
    });
  });
});

describe("scrollOffset", () => {
  it.each([
    { name: "an item in view", item: [40, 20], view: [0, 100], offset: 0 },
    { name: "an item above the view", item: [10, 20], view: [50, 100], offset: 10 },
    { name: "an item below the view", item: [180, 20], view: [50, 100], offset: 100 },
    { name: "an item cut at the top", item: [45, 20], view: [50, 100], offset: 45 },
    { name: "an item cut at the bottom", item: [140, 20], view: [50, 100], offset: 60 },
  ])("keeps $name at $offset", ({ item, view, offset }) => {
    expect(scrollOffset(item[0] ?? 0, item[1] ?? 0, view[0] ?? 0, view[1] ?? 0)).toBe(
      offset,
    );
  });
});
