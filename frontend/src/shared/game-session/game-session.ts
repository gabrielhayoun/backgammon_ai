import { createStore, type StoreApi } from "zustand/vanilla";

import type { MatchId, TurnId } from "../api/wire-ids";
import { mergeCommentary } from "../match/commentary";
import type {
  CommentaryLine,
  Decision,
  ErrorCode,
  GameCommand,
  MatchEvent,
  MatchMessage,
  MatchSnapshot,
  MatchState,
  Presence,
  Seats,
} from "../match/match-types";
import type { ReadonlyStore } from "../store/readonly-store";
import type { CommandOutcome, ConnectionState, WsClient } from "../ws/ws-client";
import {
  invalidFrameNotice,
  refusalNotice,
  type SessionNotice,
} from "./session-notice";

export type { SessionNotice };

type EventMessage = Extract<MatchMessage, { readonly type: "event" }>;

/** An event the session applied, with its place in the match's log. */
export interface AppliedEvent {
  readonly seq: number;
  readonly event: MatchEvent;
}

/** The state of {@link GameSession.store}. */
export interface GameSessionState {
  readonly matchId: MatchId;
  /** Who sits on each side, from the latest snapshot. */
  readonly seats: Seats | null;
  /** The `seq` of the last event applied, or of the snapshot taken; 0 before any. */
  readonly seq: number;
  /** The match as the server last described it. */
  readonly match: MatchState | null;
  /** The last event applied; `null` after a snapshot. */
  readonly lastEvent: AppliedEvent | null;
  /**
   * The events applied since the session started or took its last snapshot, oldest
   * first: the room's moves tab (BG-27).
   */
  readonly log: readonly AppliedEvent[];
  /**
   * What the bots said (BG-69), in `seq` order and once each: the lines of the events
   * applied and of the snapshots taken. The notices, the lines of one event and the
   * words about a silent bot are derived from it, never stored beside it (TY713).
   */
  readonly commentary: readonly CommentaryLine[];
  /** The decision this page owes now, if any. */
  readonly decision: Decision | null;
  /** The turn a command was sent for and has no answer yet; actions wait for it. */
  readonly answering: TurnId | null;
  /** Whether each seat's player is connected. */
  readonly presence: Presence | null;
  readonly notice: SessionNotice | null;
}

/** What a {@link GameSession} needs. */
export interface GameSessionOptions {
  readonly matchId: MatchId;
  /**
   * Builds the session's transport; the session passes how to read the `seq` of the
   * last event it applied, which every `hello` carries.
   */
  readonly client: (lastSeq: () => number) => WsClient;
}

function initialState(matchId: MatchId): GameSessionState {
  return {
    matchId,
    seats: null,
    seq: 0,
    match: null,
    lastEvent: null,
    log: [],
    commentary: [],
    decision: null,
    answering: null,
    presence: null,
    notice: null,
  };
}

/** A decision stays pending only while its turn is the current `seq`. */
function currentDecision(decision: Decision | null, seq: number): Decision | null {
  return decision?.turnId === seq ? decision : null;
}

/**
 * The live match of one game room (ADR-005): it applies snapshots and events in `seq`
 * order, ignores those it has already applied, resynchronises with `hello` after a gap
 * or a refusal, and holds the decision this page owes, with its graph for a play. Its
 * state is a Zustand vanilla store ({@link store}) that components read with
 * `useStore`; only its methods change it (TY712). The REST snapshot that opened the room
 * is handed over with {@link load}; from then on the socket keeps the state.
 *
 * Every state shown is one the server sent: an event's `state` replaces the match, and
 * nothing here applies a move or decides what is legal (ADR-003).
 */
export class GameSession {
  readonly matchId: MatchId;
  /** The match's state. */
  readonly store: ReadonlyStore<GameSessionState>;
  /** The connection's state, owned by the session's `WsClient`. */
  readonly connection: ReadonlyStore<ConnectionState>;
  readonly #store: StoreApi<GameSessionState>;
  readonly #client: WsClient;
  /** A `hello` is on its way after a gap or a refusal; another would add nothing. */
  #resyncPending = false;

  constructor(options: GameSessionOptions) {
    this.matchId = options.matchId;
    this.#store = createStore<GameSessionState>()(() => initialState(options.matchId));
    this.store = this.#store;
    this.#client = options.client(() => this.#store.getState().seq);
    this.connection = this.#client.store;
    this.#client.on("opened", () => {
      this.#onOpened();
    });
    this.#client.on("message", (message) => {
      this.#onMessage(message);
    });
    this.#client.on("refusal", ({ code }) => {
      this.#onRefusal(code);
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

  /**
   * Answers the pending decision. Nothing is sent when there is no decision, when the
   * decision does not list the command's type, or while a command already answers it.
   *
   * @param command - What the side does.
   */
  act(command: GameCommand): void {
    const { decision, answering } = this.#store.getState();
    if (
      decision === null ||
      answering === decision.turnId ||
      !decision.actions.includes(command.type)
    ) {
      return;
    }
    const { turnId } = decision;
    this.#update({ answering: turnId });
    void this.#answer(command, turnId);
  }

  /** Hides the notice. */
  dismissNotice(): void {
    this.#update({ notice: null });
  }

  async #answer(command: GameCommand, turnId: TurnId): Promise<void> {
    const outcome: CommandOutcome = await this.#client.send(command, turnId);
    const free = this.#store.getState().answering === turnId ? { answering: null } : {};
    if (outcome.kind === "refused") {
      this.#update({ ...free, notice: refusalNotice(outcome.code) });
      this.#resync();
      return;
    }
    this.#update(free);
  }

  #onOpened(): void {
    // A new connection resends what is owed after its `hello`.
    this.#resyncPending = false;
    this.#update({ decision: null });
  }

  #onMessage(message: MatchMessage): void {
    switch (message.type) {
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
      case "decision_required":
        this.#receiveDecision(message.decision);
        return;
    }
  }

  #takeSnapshot(
    snapshot: MatchSnapshot,
    commentary: readonly CommentaryLine[] = [],
  ): void {
    const state = this.#store.getState();
    this.#update({
      seats: snapshot.seats,
      seq: snapshot.seq,
      match: snapshot.state,
      lastEvent: null,
      log: [],
      // The recent lines may repeat lines already held: the merge keeps each once.
      commentary: mergeCommentary(state.commentary, commentary),
      decision: currentDecision(state.decision, snapshot.seq),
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
      decision: currentDecision(state.decision, seq),
    });
  }

  #receiveDecision(decision: Decision): void {
    const { seq } = this.#store.getState();
    if (decision.turnId > seq) {
      this.#resync();
      return;
    }
    if (decision.turnId === seq) {
      this.#update({ decision });
    }
  }

  #onRefusal(code: ErrorCode): void {
    this.#update({ notice: refusalNotice(code) });
    // After this refusal the server closes the socket with 4426.
    if (code !== "UNSUPPORTED_PROTOCOL_VERSION") {
      this.#resync();
    }
  }

  #resync(): void {
    if (!this.#resyncPending && this.#client.resync()) {
      this.#resyncPending = true;
    }
  }

  #update(change: Partial<GameSessionState>): void {
    this.#store.setState(change);
  }
}
