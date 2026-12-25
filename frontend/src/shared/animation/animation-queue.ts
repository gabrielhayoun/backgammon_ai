import { createStore, type StoreApi } from "zustand/vanilla";

import type { BoardPosition, Side } from "../../domain/board";
import { positionAfter } from "../../domain/move";
import type { SoundCue, SoundPlayer } from "../audio/sound-cue";
import type { GameSessionState } from "../game-session/game-session";
import type { CheckerMove, MatchEvent, MatchState } from "../match/match-types";
import { type AnimationSpeed, speedFactor } from "../preferences/preferences";
import type { ReadonlyStore } from "../store/readonly-store";
import type { Scheduler } from "../ws/scheduler";

/** How long one hop takes at normal speed, in milliseconds (FR-407). */
export const HOP_MS = 220;
/** How long a move that hits takes: the hit checker flies to the bar meanwhile. */
export const HIT_MS = 330;
/** How long the dice tumble. */
export const DICE_MS = 400;
/** More events waiting than this, and the queue skips to the latest state. */
export const MAX_BACKLOG = 3;

/** What the board animates now, once it shows the step's state. */
export type AnimationStep =
  /** One checker move of a play: from the position `before` to the one shown. */
  | {
      readonly id: number;
      readonly kind: "move";
      readonly side: Side;
      readonly move: CheckerMove;
      readonly before: BoardPosition;
      readonly durationMs: number;
    }
  /** The dice that were just rolled tumble into place. */
  | { readonly id: number; readonly kind: "dice"; readonly durationMs: number };

/** The state of {@link AnimationQueue.store}: what the board shows, and what moves. */
export interface AnimationState {
  /** The match as shown: a state the server sent, or one of its play's steps. */
  readonly match: MatchState | null;
  readonly step: AnimationStep | null;
}

/** The speed, and whether the system asks for reduced motion, read at each event. */
export interface AnimationTiming {
  readonly speed: AnimationSpeed;
  readonly reducedMotion: boolean;
}

/** What a queue reads of a session: the match and the last event applied to it. */
export type AnimatedState = Pick<GameSessionState, "match" | "lastEvent">;

/** What an {@link AnimationQueue} needs. */
export interface AnimationQueueOptions {
  /** The session whose events it plays: a player's, or a watcher's (BG-71). */
  readonly session: ReadonlyStore<AnimatedState>;
  readonly scheduler: Scheduler;
  readonly timing: () => AnimationTiming;
  readonly sounds?: SoundPlayer;
  /** Whether a side's plays are made on this page, where they are drawn already. */
  readonly isOwnSide: (side: Side) => boolean;
}

interface Item {
  readonly event: MatchEvent;
  readonly before: MatchState | null;
  readonly after: MatchState | null;
}

interface Frame {
  readonly match: MatchState | null;
  readonly step: AnimationStep;
  readonly cue: SoundCue;
}

function isRoll(event: MatchEvent): boolean {
  return event.type === "dice_rolled" || event.type === "opening_rolled";
}

function cueOf(event: MatchEvent): SoundCue | null {
  if (isRoll(event)) {
    return "dice";
  }
  if (event.type !== "play_made" || event.moves.length === 0) {
    return null;
  }
  return event.moves.some((move) => move.hit) ? "hit" : "checker";
}

/**
 * Plays a session's events on the board (BG-28, Y221): it observes the session's store
 * and shows each applied event in `seq` order, one step at a time. A roll tumbles its
 * dice; an opponent's play moves one checker per step, each step showing the position
 * after that move (the server's moves drawn on its previous state, as the protocol
 * describes); every other event shows its state at once. Steps last their base duration
 * times the speed factor, or nothing with reduced motion. A snapshot, or a backlog of
 * more than {@link MAX_BACKLOG} events, jumps to the session's state. When nothing
 * plays, the store holds the session's state.
 */
export class AnimationQueue {
  /** What the board shows. */
  readonly store: ReadonlyStore<AnimationState>;
  readonly #store: StoreApi<AnimationState>;
  readonly #options: AnimationQueueOptions;
  #pending: Item[] = [];
  #cancel: (() => void) | null = null;
  #nextId = 1;

  constructor(options: AnimationQueueOptions) {
    this.#options = options;
    this.#store = createStore<AnimationState>()(() => ({
      match: options.session.getState().match,
      step: null,
    }));
    this.store = this.#store;
  }

  /**
   * Shows the session's state, then plays its events until the signal aborts (TY502).
   *
   * @param signal - Aborts when the board is no longer shown.
   */
  run(signal: AbortSignal): void {
    if (signal.aborted) {
      return;
    }
    const { session } = this.#options;
    this.#reset(session.getState());
    const unsubscribe = session.subscribe((state, previous) => {
      this.#follow(state, previous);
    });
    signal.addEventListener(
      "abort",
      () => {
        unsubscribe();
        this.#stopTimer();
        this.#pending = [];
      },
      { once: true },
    );
  }

  #follow(state: AnimatedState, previous: AnimatedState): void {
    const { lastEvent } = state;
    if (lastEvent !== null && lastEvent !== previous.lastEvent) {
      this.#pending.push({
        event: lastEvent.event,
        before: previous.match,
        after: state.match,
      });
      if (this.#pending.length > MAX_BACKLOG) {
        this.#reset(state);
      } else if (this.#cancel === null) {
        this.#playNext();
      }
      return;
    }
    if (state.match !== previous.match) {
      // A snapshot: what was playing is out of date.
      this.#reset(state);
    }
  }

  #reset(state: AnimatedState): void {
    this.#stopTimer();
    this.#pending = [];
    this.#show(state.match, null);
  }

  #playNext(): void {
    for (
      let item = this.#pending.shift();
      item !== undefined;
      item = this.#pending.shift()
    ) {
      const frames = this.#framesOf(item);
      if (frames.length > 0) {
        this.#playFrames(frames, item.after);
        return;
      }
      this.#show(item.after, null);
    }
    this.#show(this.#options.session.getState().match, null);
  }

  #playFrames(frames: readonly Frame[], after: MatchState | null): void {
    const [frame, ...rest] = frames;
    if (frame === undefined) {
      this.#show(after, null);
      this.#playNext();
      return;
    }
    this.#show(frame.match, frame.step);
    this.#options.sounds?.play(frame.cue);
    this.#cancel = this.#options.scheduler.schedule(frame.step.durationMs, () => {
      this.#cancel = null;
      this.#playFrames(rest, after);
    });
  }

  #framesOf(item: Item): readonly Frame[] {
    const { reducedMotion, speed } = this.#options.timing();
    if (reducedMotion) {
      const cue = cueOf(item.event);
      if (cue !== null) {
        this.#options.sounds?.play(cue);
      }
      return [];
    }
    const factor = speedFactor(speed);
    const { event, before, after } = item;
    if (isRoll(event)) {
      return (after?.game?.dice ?? null) === null
        ? []
        : [{ match: after, step: this.#dice(DICE_MS * factor), cue: "dice" }];
    }
    if (event.type !== "play_made" || this.#options.isOwnSide(event.side)) {
      return [];
    }
    return this.#hops(event.side, event.moves, before, factor);
  }

  #dice(durationMs: number): AnimationStep {
    return { id: this.#nextId++, kind: "dice", durationMs };
  }

  #hops(
    side: Side,
    moves: readonly CheckerMove[],
    before: MatchState | null,
    factor: number,
  ): readonly Frame[] {
    const game = before?.game;
    if (before === null || game === undefined || game === null) {
      return [];
    }
    const frames: Frame[] = [];
    let position = game.position;
    try {
      for (const move of moves) {
        const next = positionAfter(position, side, [move]);
        frames.push({
          match: { ...before, game: { ...game, position: next } },
          step: {
            id: this.#nextId++,
            kind: "move",
            side,
            move,
            before: position,
            durationMs: (move.hit ? HIT_MS : HOP_MS) * factor,
          },
          cue: move.hit ? "hit" : "checker",
        });
        position = next;
      }
    } catch (error) {
      // Moves that do not fit the previous state: show the event's state at once.
      if (error instanceof RangeError) {
        return [];
      }
      throw error;
    }
    return frames;
  }

  #stopTimer(): void {
    this.#cancel?.();
    this.#cancel = null;
  }

  #show(match: MatchState | null, step: AnimationStep | null): void {
    this.#store.setState({ match, step }, true);
  }
}
