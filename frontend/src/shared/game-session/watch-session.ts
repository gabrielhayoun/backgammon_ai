import { createStore, type StoreApi } from "zustand/vanilla";

import type { Side } from "../../domain/board";
import type { MatchId } from "../api/wire-ids";
import { mergeCommentary } from "../match/commentary";
import type {
  CommentaryLine,
  MatchSnapshot,
  MatchState,
  Presence,
  Seats,
  WatcherMessage,
} from "../match/match-types";
import type { ReadonlyStore } from "../store/readonly-store";
import type { ConnectionState } from "../ws/match-link";
import type { WatchClient, WatchMessage } from "../ws/watch-client";
import type { AppliedEvent } from "./game-session";
import {
  invalidFrameNotice,
  refusalNotice,
  type SessionNotice,
} from "./session-notice";

type EventMessage = Extract<WatcherMessage, { readonly type: "event" }>;

/** The state of {@link WatchSession.store}. */
export interface WatchState {
  readonly matchId: MatchId;
  /** Who plays each side, from the welcome or the latest snapshot. */
  readonly seats: Seats | null;
  /** The side drawn at the bottom of the board: the server's, White until it says. */
  readonly perspective: Side;
  /** The `seq` of the last event applied, or of the snapshot taken; 0 before any. */
  readonly seq: number;
  /** The match as the server last described it. */
  readonly match: MatchState | null;
  /** The last event applied; `null` after a snapshot. */
  readonly lastEvent: AppliedEvent | null;
  /** The events applied since the session started or took its last snapshot. */
  readonly log: readonly AppliedEvent[];
  /**
   * What the bots said (BG-69), in `seq` order and once each, as a player's session
   * keeps it: a watcher reads Claude against Claude here.
   */
  readonly commentary: readonly CommentaryLine[];
  /** Whether each seat's player is connected. */
  readonly presence: Presence | null;
  readonly notice: SessionNotice | null;
}

/** What a {@link WatchSession} needs. */
export interface WatchSessionOptions {
  readonly matchId: MatchId;
  /**
   * Builds the session's transport; the session passes how to read the `seq` of the
   * last event it applied, which every `hello` carries.
   */
  readonly client: (lastSeq: () => number) => WatchClient;
}

function initialState(matchId: MatchId): WatchState {
  return {
    matchId,
    seats: null,
    perspective: "white",
    seq: 0,
    match: null,
    lastEvent: null,
    log: [],
    commentary: [],
    presence: null,
    notice: null,
  };
}

/**
 * The live match of a watcher (BG-71, ADR-017): it applies snapshots and events in `seq`
 * order, ignores those it has already applied and resynchronises with `hello` after a
 * gap, as a player's {@link GameSession} does, and holds what the page shows. It has no
 * decision and no method that acts: a watcher's transport cannot send a command, so
 * nothing here can (TY600). Its state is a Zustand vanilla store ({@link store}) that
 * components read with `useStore`; only its methods change it (TY712).
 *
 * Every state shown is one the server sent: an event's `state` replaces the match, and
 * nothing here applies a move or decides what is legal (ADR-003).
 */
export class WatchSession {
  readonly matchId: MatchId;
  /** The match's state. */
  readonly store: ReadonlyStore<WatchState>;
  /** The connection's state, owned by the session's `WatchClient`. */
  readonly connection: ReadonlyStore<ConnectionState>;
  readonly #store: StoreApi<WatchState>;
  readonly #client: WatchClient;
  /** A `hello` is on its way after a gap; another would add nothing. */
  #resyncPending = false;

  constructor(options: WatchSessionOptions) {
    this.matchId = options.matchId;
    this.#store = createStore<WatchState>()(() => initialState(options.matchId));
    this.store = this.#store;
    this.#client = options.client(() => this.#store.getState().seq);
    this.connection = this.#client.store;
    this.#client.on("opened", () => {
      // A new connection catches up after its `hello`.
      this.#resyncPending = false;
    });
    this.#client.on("message", (message) => {
      this.#onMessage(message);
    });
    this.#client.on("refusal", ({ code }) => {
      this.#update({ notice: refusalNotice(code) });
    });
    this.#client.on("invalidFrame", ({ issues }) => {
      this.#update({ notice: invalidFrameNotice(issues) });
    });
  }

  /**
   * Adopts a snapshot loaded over REST, unless the session already holds a newer state.
   *
   * @param snapshot - A snapshot of this session's match.
   * @throws RangeError when the snapshot belongs to another match.
   */
  load(snapshot: MatchSnapshot): void {
    if (snapshot.matchId !== this.matchId) {
      throw new RangeError(
        `The session of ${this.matchId} cannot load a snapshot of ${snapshot.matchId}.`,
      );
    }
    const state = this.#store.getState();
    if (state.match === null || snapshot.seq > state.seq) {
      this.#takeSnapshot(snapshot);
    }
  }

  /**
   * Connects to the match's socket until `signal` aborts (TY502).
   *
   * @param signal - Ends the connection when it aborts.
   */
  connect(signal: AbortSignal): void {
    this.#client.connect(signal);
  }

  /** Hides the notice. */
  dismissNotice(): void {
    this.#update({ notice: null });
  }

  #onMessage(message: WatchMessage): void {
    switch (message.type) {
      case "welcome":
        this.#update({ seats: message.seats, perspective: message.perspective });
        return;
      case "snapshot":
        this.#resyncPending = false;
        this.#takeSnapshot(message.snapshot, message.commentary);
        return;
      case "event":
        this.#applyEvent(message);
        return;
      case "presence":
        // The server sends the presence after every catch-up.
        this.#resyncPending = false;
        this.#update({ presence: message.presence });
        return;
    }
  }

  #takeSnapshot(
    snapshot: MatchSnapshot,
    commentary: readonly CommentaryLine[] = [],
  ): void {
    this.#update({
      seats: snapshot.seats,
      seq: snapshot.seq,
      match: snapshot.state,
      lastEvent: null,
      log: [],
      // The recent lines may repeat lines already held: the merge keeps each once.
      commentary: mergeCommentary(this.#store.getState().commentary, commentary),
    });
  }

  #applyEvent({ seq, event, state: match, commentary }: EventMessage): void {
    const state = this.#store.getState();
    if (seq <= state.seq) {
      return;
    }
    if (seq > state.seq + 1) {
      this.#resync();
      return;
    }
    this.#resyncPending = false;
    const applied: AppliedEvent = { seq, event };
    this.#update({
      seq,
      match,
      lastEvent: applied,
      log: [...state.log, applied],
      commentary: mergeCommentary(state.commentary, commentary),
    });
  }

  #resync(): void {
    if (!this.#resyncPending && this.#client.resync()) {
      this.#resyncPending = true;
    }
  }

  #update(change: Partial<WatchState>): void {
    this.#store.setState(change);
  }
}
