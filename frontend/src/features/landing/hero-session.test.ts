import { describe, expect, it } from "vitest";

import { toReplayPage } from "../../shared/match";
import { FINISHED_REPLAY } from "../../test/replay-fixtures";
import { HeroSession } from "./hero-session";

const REPLAY = toReplayPage(FINISHED_REPLAY, 0);

describe("HeroSession", () => {
  it("starts on the frame it is given, with nothing to animate", () => {
    const session = new HeroSession(REPLAY, 4);

    expect(session.index).toBe(4);
    expect(session.store.getState().match).toBe(REPLAY.frames[4]?.state);
    expect(session.store.getState().lastEvent).toBeNull();
    expect(session.store.getState().seats).toBe(REPLAY.seats);
  });

  it("shows the next frame as an event, which the queue animates", () => {
    const session = new HeroSession(REPLAY);
    const seen: (number | null)[] = [];
    session.store.subscribe((state) => seen.push(state.lastEvent?.seq ?? null));

    session.show(1);
    session.show(2);

    expect(seen).toEqual([2, 3]);
    const { lastEvent, match } = session.store.getState();
    expect(lastEvent?.event).toBe(REPLAY.frames[2]?.event);
    expect(match).toBe(REPLAY.frames[2]?.state);
  });

  it("shows any other frame as a jump", () => {
    const session = new HeroSession(REPLAY);
    session.show(1);

    session.show(9);
    expect(session.store.getState().lastEvent).toBeNull();
    expect(session.store.getState().match).toBe(REPLAY.frames[9]?.state);

    session.show(0); // back to the start, as the loop does
    expect(session.store.getState().lastEvent).toBeNull();
    expect(session.index).toBe(0);
  });

  it("does nothing for the frame already shown", () => {
    const session = new HeroSession(REPLAY, 3);
    let changes = 0;
    session.store.subscribe(() => {
      changes += 1;
    });

    session.show(3);

    expect(changes).toBe(0);
  });

  it("refuses a frame the recording does not have", () => {
    expect(() => new HeroSession(REPLAY, 99)).toThrow(RangeError);
    expect(() => new HeroSession({ ...REPLAY, frames: [] })).toThrow(RangeError);
    const session = new HeroSession(REPLAY);
    expect(() => {
      session.show(REPLAY.frames.length);
    }).toThrow(RangeError);
  });
});
