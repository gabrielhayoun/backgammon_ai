import { createStore, type StoreApi } from "zustand/vanilla";

import type { AppliedEvent } from "../../shared/game-session";
import type { MatchState, Replay, ReplayFrame, Seats } from "../../shared/match";
import type { ReadonlyStore } from "../../shared/store/readonly-store";

/** The state of {@link HeroSession.store}: what an animation queue follows. */
export interface HeroSessionState {
  /** Who plays each side, from the recording. */
  readonly seats: Seats;
  /** The match as the frame shown describes it. */
  readonly match: MatchState;
  /** The event just applied; `null` after a jump, where nothing is to be animated. */
  readonly lastEvent: AppliedEvent | null;
}

/**
 * The recording as a session the game room's animation queue can follow (BG-76): a local,
 * read-only store, with no socket. `show(i)` puts the match as frame `i` describes it:
 * the frame that follows the one shown arrives as an event, which the queue animates;
 * any other is a jump, a snapshot, which the queue shows at once. The states are the
 * server's, as recorded (ADR-003): nothing here works out a position.
 */
export class HeroSession {
  /** What the board follows. */
  readonly store: ReadonlyStore<HeroSessionState>;
  readonly #store: StoreApi<HeroSessionState>;
  readonly #frames: readonly ReplayFrame[];
  #index: number;

  /**
   * @param replay - The recorded match; it must have a frame.
   * @param index - The frame to show first.
   * @throws RangeError if the replay has no frame at `index`.
   */
  constructor(replay: Replay, index = 0) {
    this.#frames = replay.frames;
    const first = this.#frames[index];
    if (first === undefined) {
      throw new RangeError(`The recording has no frame ${String(index)}.`);
    }
    this.#index = index;
    this.#store = createStore<HeroSessionState>()(() => ({
      seats: replay.seats,
      match: first.state,
      lastEvent: null,
    }));
    this.store = this.#store;
  }

  /** The index of the frame shown. */
  get index(): number {
    return this.#index;
  }

  /**
   * Shows a frame; nothing happens when it is the one already shown.
   *
   * @param index - The frame's index, from 0.
   * @throws RangeError if the recording has no such frame.
   */
  show(index: number): void {
    const frame = this.#frames[index];
    if (frame === undefined) {
      throw new RangeError(`The recording has no frame ${String(index)}.`);
    }
    if (index === this.#index) {
      return;
    }
    const follows = index === this.#index + 1;
    this.#index = index;
    this.#store.setState({
      match: frame.state,
      lastEvent: follows ? { seq: frame.seq, event: frame.event } : null,
    });
  }
}
