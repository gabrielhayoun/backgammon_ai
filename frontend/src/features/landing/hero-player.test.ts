import { describe, expect, it } from "vitest";

import { DICE_MS, HIT_MS, HOP_MS } from "../../shared/animation";
import { type MatchEvent, type ReplayFrame, toReplayFrame } from "../../shared/match";
import { FINISHED_REPLAY } from "../../test/replay-fixtures";
import {
  dwellMs,
  END_HOLD_MS,
  EVENT_BEAT_MS,
  heroReducer,
  initialHeroState,
  PLAY_BEAT_MS,
  REDUCED_DWELL_MS,
  ROLL_BEAT_MS,
  STILL_AFTER,
  stillIndex,
} from "./hero-player";

const FRAMES: readonly ReplayFrame[] = FINISHED_REPLAY.frames.map(toReplayFrame);

function frameOf(event: MatchEvent): ReplayFrame {
  const [first] = FRAMES;
  if (first === undefined) {
    throw new Error("The fixture has no frames.");
  }
  return { ...first, event };
}

const NORMAL = { factor: 1, reducedMotion: false, isLast: false };

describe("initialHeroState", () => {
  it("plays from the first frame", () => {
    expect(initialHeroState(FRAMES, false)).toEqual({
      playing: true,
      index: 0,
      last: FRAMES.length - 1,
    });
  });

  it("waits on a still position with reduced motion", () => {
    const state = initialHeroState(FRAMES, true);

    expect(state.playing).toBe(false);
    expect(state.index).toBe(stillIndex(FRAMES));
  });

  it("copes with a recording of no frames", () => {
    expect(initialHeroState([], false)).toEqual({ playing: true, index: 0, last: 0 });
  });
});

describe("stillIndex", () => {
  // A game of rolls and plays, one after the other, from the fixture's first frame.
  const roll: MatchEvent = { type: "dice_rolled", side: "white", dice: [3, 1] };
  const play: MatchEvent = { type: "play_made", side: "white", moves: [] };
  const game = Array.from({ length: 40 }, (_, index) =>
    frameOf(index % 2 === 0 ? roll : play),
  );

  it("is the first play made once a game is under way", () => {
    const index = stillIndex(game);

    expect(index).toBe(STILL_AFTER + 1);
    expect(game[index]?.event.type).toBe("play_made");
  });

  it("is the last frame of a recording with no such play, and 0 of an empty one", () => {
    expect(stillIndex(FRAMES.slice(0, 3))).toBe(2);
    expect(stillIndex(game.slice(0, STILL_AFTER))).toBe(STILL_AFTER - 1);
    expect(stillIndex([])).toBe(0);
  });
});

describe("heroReducer", () => {
  const playing = { playing: true, index: 3, last: 10 };

  it("pauses and plays again where it stopped", () => {
    const paused = heroReducer(playing, { type: "pause" });

    expect(paused).toEqual({ playing: false, index: 3, last: 10 });
    expect(heroReducer(paused, { type: "play" })).toEqual(playing);
  });

  it("keeps the same state for a press that changes nothing", () => {
    expect(heroReducer(playing, { type: "play" })).toBe(playing);
    const paused = { ...playing, playing: false };
    expect(heroReducer(paused, { type: "pause" })).toBe(paused);
  });

  it("moves to the next frame on a tick", () => {
    expect(heroReducer(playing, { type: "tick" }).index).toBe(4);
  });

  it("loops from the last frame to the first, still playing", () => {
    const end = { ...playing, index: 10 };

    expect(heroReducer(end, { type: "tick" })).toEqual({ ...end, index: 0 });
  });

  it("ignores a tick that arrives after a pause", () => {
    const paused = { ...playing, playing: false };

    expect(heroReducer(paused, { type: "tick" })).toBe(paused);
  });

  it("starts playing again from the last frame when the visitor presses Play there", () => {
    const end = { playing: false, index: 10, last: 10 };
    const resumed = heroReducer(end, { type: "play" });

    expect(heroReducer(resumed, { type: "tick" }).index).toBe(0);
  });
});

describe("dwellMs", () => {
  const hop = { from: 8, to: 5, die: 3 } as const;

  it("lets the dice tumble, then a beat", () => {
    const roll = frameOf({ type: "dice_rolled", side: "white", dice: [3, 1] });

    expect(dwellMs(roll, NORMAL)).toBe(DICE_MS + ROLL_BEAT_MS);
  });

  it("gives a play the time of its hops, a hit longer than a step, then a beat", () => {
    const play = frameOf({
      type: "play_made",
      side: "white",
      moves: [
        { ...hop, hit: false },
        { ...hop, hit: true },
      ],
    });

    expect(dwellMs(play, NORMAL)).toBe(HOP_MS + HIT_MS + PLAY_BEAT_MS);
  });

  it("gives any other event a beat", () => {
    const start = frameOf({
      type: "game_started",
      number: 1,
      score: { white: 0, black: 0 },
      crawford: "none",
    });

    expect(dwellMs(start, NORMAL)).toBe(EVENT_BEAT_MS);
  });

  it("scales with the guest's animation speed", () => {
    const roll = frameOf({ type: "dice_rolled", side: "black", dice: [6, 6] });

    expect(dwellMs(roll, { ...NORMAL, factor: 0.5 })).toBe(
      (DICE_MS + ROLL_BEAT_MS) / 2,
    );
    expect(dwellMs(roll, { ...NORMAL, factor: 1.5 })).toBe(
      (DICE_MS + ROLL_BEAT_MS) * 1.5,
    );
  });

  it("gives every position the same time with reduced motion", () => {
    const roll = frameOf({ type: "dice_rolled", side: "white", dice: [2, 1] });

    expect(dwellMs(roll, { ...NORMAL, reducedMotion: true })).toBe(REDUCED_DWELL_MS);
  });

  it("holds the match's last position longest, in either motion setting", () => {
    const end = frameOf({ type: "match_won", winner: "white" });

    expect(dwellMs(end, { ...NORMAL, isLast: true })).toBe(END_HOLD_MS);
    expect(dwellMs(end, { ...NORMAL, reducedMotion: true, isLast: true })).toBe(
      END_HOLD_MS,
    );
  });
});
