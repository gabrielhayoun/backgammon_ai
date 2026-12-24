import { describe, expect, it } from "vitest";

import { countCheckers } from "../../domain/board";
import type { Side } from "../../domain/board";
import { createTestSession } from "../../test/game-sessions";
import {
  eventFrame,
  newMatchSnapshot,
  snapshotFrame,
} from "../../test/protocol-frames";
import type { SoundCue } from "../audio/sound-cue";
import type { AnimationSpeed } from "../preferences/feel-preferences";
import { AnimationQueue, DICE_MS, HOP_MS } from "./animation-queue";

interface Setup {
  readonly reducedMotion?: boolean;
  readonly speed?: AnimationSpeed;
  readonly ownSides?: readonly Side[];
  readonly loadSeq?: number;
}

function setup({
  reducedMotion = false,
  speed = "normal",
  ownSides = [],
  loadSeq = 3,
}: Setup = {}) {
  const test = createTestSession(newMatchSnapshot(loadSeq));
  const cues: SoundCue[] = [];
  const queue = new AnimationQueue({
    session: test.session.store,
    scheduler: test.scheduler,
    timing: () => ({ speed, reducedMotion }),
    sounds: { play: (cue) => cues.push(cue) },
    isOwnSide: (side) => ownSides.includes(side),
  });
  const controller = new AbortController();
  queue.run(controller.signal);
  test.session.connect(new AbortController().signal);
  test.server.accept();
  const deliver = (...frames: unknown[]) => {
    for (const frame of frames) {
      test.server.last.deliver(frame);
    }
  };
  const shown = () => queue.store.getState();
  const white = (pip: number) => {
    const game = shown().match?.game;
    return game === undefined || game === null
      ? -1
      : countCheckers(game.position, "white", pip);
  };
  return { ...test, queue, cues, controller, deliver, shown, white };
}

describe("AnimationQueue", () => {
  it("shows the session's state while nothing plays", () => {
    const { session, shown } = setup();

    expect(shown()).toEqual({ match: session.store.getState().match, step: null });
  });

  it("tumbles the dice of a roll, then rests on the session's state", () => {
    const { session, scheduler, deliver, shown, cues } = setup();

    deliver(eventFrame("event-opening-rolled", 4));

    expect(shown().step).toMatchObject({ kind: "dice", durationMs: DICE_MS });
    expect(shown().match).toBe(session.store.getState().match);
    expect(cues).toEqual(["dice"]);
    scheduler.advance(DICE_MS);
    expect(shown()).toEqual({ match: session.store.getState().match, step: null });
  });

  it("plays an opponent's play one hop at a time, in order, then its state", () => {
    const { session, scheduler, deliver, shown, cues, white } = setup({ loadSeq: 7 });
    deliver(eventFrame("event-dice-rolled", 8));
    scheduler.advance(DICE_MS);

    // White's 13/7 8/7, as Black's page sees it.
    deliver(eventFrame("event-play-made", 9));

    expect(shown().step).toMatchObject({
      kind: "move",
      side: "white",
      move: { from: 13, to: 7, hit: false },
      durationMs: HOP_MS,
    });
    expect([white(13), white(8), white(7)]).toEqual([3, 2, 3]);
    scheduler.advance(HOP_MS);
    expect(shown().step).toMatchObject({ kind: "move", move: { from: 8, to: 7 } });
    expect([white(13), white(8), white(7)]).toEqual([3, 1, 4]);
    scheduler.advance(HOP_MS);
    expect(shown()).toEqual({ match: session.store.getState().match, step: null });
    expect(cues).toEqual(["dice", "checker", "checker"]);
  });

  it("plays events strictly in seq order, one after the other", () => {
    const { scheduler, deliver, shown } = setup({ loadSeq: 7 });

    deliver(eventFrame("event-dice-rolled", 8), eventFrame("event-play-made", 9));

    expect(shown().step?.kind).toBe("dice");
    scheduler.advance(DICE_MS);
    expect(shown().step?.kind).toBe("move");
    scheduler.advance(2 * HOP_MS);
    expect(shown().step).toBeNull();
  });

  it("applies a play of this page's side at once: it is already on the board", () => {
    const { session, deliver, shown, scheduler } = setup({
      loadSeq: 8,
      ownSides: ["white"],
    });

    deliver(eventFrame("event-play-made", 9));

    expect(shown()).toEqual({ match: session.store.getState().match, step: null });
    expect(scheduler.pending).toEqual([]);
  });

  it("applies the other events at once", () => {
    const { session, deliver, shown } = setup({ loadSeq: 5 });

    deliver(eventFrame("event-cube-offered", 6));

    expect(shown()).toEqual({ match: session.store.getState().match, step: null });
  });

  it("scales the durations by the speed", () => {
    const { deliver, shown } = setup({ speed: "fast" });

    deliver(eventFrame("event-opening-rolled", 4));

    expect(shown().step?.durationMs).toBe(DICE_MS / 2);
  });

  it("updates at once with reduced motion, and still sounds each event once", () => {
    const { session, deliver, shown, scheduler, cues } = setup({
      loadSeq: 7,
      reducedMotion: true,
    });

    deliver(eventFrame("event-dice-rolled", 8), eventFrame("event-play-made", 9));

    expect(shown()).toEqual({ match: session.store.getState().match, step: null });
    expect(scheduler.pending).toEqual([]);
    expect(cues).toEqual(["dice", "checker"]);
  });

  it("drops what is playing for a snapshot", () => {
    const { session, scheduler, deliver, shown } = setup({ loadSeq: 7 });
    deliver(eventFrame("event-dice-rolled", 8), eventFrame("event-play-made", 9));

    deliver(snapshotFrame(12));

    expect(shown()).toEqual({ match: session.store.getState().match, step: null });
    expect(scheduler.pending).toEqual([]);
  });

  it("catches up at once when more than three events wait", () => {
    const { session, scheduler, deliver, shown } = setup({ loadSeq: 7 });

    deliver(
      eventFrame("event-dice-rolled", 8),
      eventFrame("event-play-made", 9),
      eventFrame("event-cube-offered", 10),
      eventFrame("event-cube-taken", 11),
      eventFrame("event-resign-offered", 12),
    );

    expect(shown()).toEqual({ match: session.store.getState().match, step: null });
    expect(scheduler.pending).toEqual([]);
  });

  it("stops following the session once aborted", () => {
    const { controller, deliver, shown, scheduler } = setup();
    deliver(eventFrame("event-opening-rolled", 4));
    const before = shown();

    controller.abort();
    deliver(eventFrame("event-dice-rolled", 5));

    expect(scheduler.pending).toEqual([]);
    expect(shown().match).toBe(before.match);
  });

  it("does not run when its signal has already aborted", () => {
    const test = createTestSession(newMatchSnapshot(3));
    const queue = new AnimationQueue({
      session: test.session.store,
      scheduler: test.scheduler,
      timing: () => ({ speed: "normal", reducedMotion: false }),
      isOwnSide: () => false,
    });

    queue.run(AbortSignal.abort());
    test.session.connect(new AbortController().signal);
    test.server.accept();
    test.server.last.deliver(eventFrame("event-opening-rolled", 4));

    expect(queue.store.getState().step).toBeNull();
  });
});
